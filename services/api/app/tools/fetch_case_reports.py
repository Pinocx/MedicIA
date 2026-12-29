"""Descarga reportes de casos oftalmologicos publicados con licencia abierta.

Fuente: PubMed Central. Busca con ESearch y descarga desde el servicio oficial
de archivos de PMC en AWS (bucket publico pmc-oa-opendata). Solo guarda PDF con
licencia CC BY o CC0, no retractados y con la suma MD5 correcta.

Uso (dentro del contenedor):
    python -m app.tools.fetch_case_reports --dry-run
    python -m app.tools.fetch_case_reports --per-condition 5
"""
import argparse
import csv
import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
BUCKET = "https://pmc-oa-opendata.s3.amazonaws.com"
MAX_BYTES = 60 * 1024 * 1024
ALLOWED = {"CC BY", "CC0"}
FIELDS = ["archivo", "sha256", "pmcid", "doi", "titulo", "cita", "licencia", "condicion", "descargado"]
CONDITIONS = {
    "glaucoma": "glaucoma[Title]",
    "retinopatia_diabetica": '("diabetic retinopathy"[Title] OR "diabetic macular edema"[Title])',
    "dmae": '"macular degeneration"[Title]',
    "catarata": "cataract[Title]",
    "conjuntivitis": "(conjunctivitis[Title] OR keratoconjunctivitis[Title])",
    "errores_refractivos": "(myopia[Title] OR astigmatism[Title] OR hyperopia[Title])",
    "desprendimiento_retina": '"retinal detachment"[Title]',
}


# Estudios de tratamiento o series: aportan poco al diagnostico de un caso.
EXCLUDED = ["efficacy", "safety", "retrospective", "prospective", '"systematic review"',
            "implantation", "implant", "surgery", "injection", "rehabilitation",
            "tube", "tubes", "shunt", "drainage"]


def http_get(url: str, limit: int = MAX_BYTES, tries: int = 3) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "medic-ia/0.1 (uso local)"})
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read(limit + 1)
            if len(body) > limit:
                raise ValueError("archivo demasiado grande")
            return body
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == tries:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries:
                raise
        time.sleep(2 * attempt)
    raise RuntimeError("sin respuesta")


def search_url(condition_query: str, retmax: int) -> str:
    term = (
        f'{condition_query} AND "case report"[Title] '
        f'NOT ({" OR ".join(w + "[Title]" for w in EXCLUDED)}) '
        'AND "open access"[filter] AND ("cc by license"[filter] OR "cc0 license"[filter])'
    )
    return f"{ESEARCH}?" + urllib.parse.urlencode(
        {"db": "pmc", "retmode": "json", "sort": "relevance", "retmax": retmax,
         "tool": "medic-ia", "term": term}
    )


def parse_search(body: bytes) -> list[str]:
    result = json.loads(body)["esearchresult"]
    if "ERROR" in result:
        raise RuntimeError(f"ESearch: {result['ERROR']}")
    return [f"PMC{i}" for i in result.get("idlist", [])]


def parse_versions(body: bytes, pmcid: str) -> list[str]:
    """Versiones disponibles, de la mas reciente a la mas antigua."""
    found = []
    for el in ET.fromstring(body).iter():
        m = re.fullmatch(rf"{pmcid}\.(\d+)/", el.text or "") if el.tag.endswith("Prefix") else None
        if m:
            found.append(int(m[1]))
    return [f"{pmcid}.{n}" for n in sorted(set(found), reverse=True)]


def norm_license(code: str | None) -> str:
    return re.sub(r"[\s_]+", " ", code or "").strip().upper()


def rejection(meta: dict) -> str | None:
    if str(meta.get("is_retracted")).lower() in {"true", "yes"}:
        return "retractado"
    if norm_license(meta.get("license_code")) not in ALLOWED:
        return f"licencia {meta.get('license_code')}"
    if not meta.get("pdf_url"):
        return "sin PDF"
    return None


def pdf_location(pdf_url: str) -> tuple[str, str]:
    """s3://bucket/clave?md5=... -> (URL HTTPS, md5)."""
    u = urllib.parse.urlsplit(pdf_url)
    if u.scheme != "s3" or u.netloc != "pmc-oa-opendata":
        raise ValueError("origen de PDF inesperado")
    md5 = urllib.parse.parse_qs(u.query).get("md5", [""])[0].lower()
    if not re.fullmatch(r"[0-9a-f]{32}", md5):
        raise ValueError("PDF sin suma de control")
    return BUCKET + urllib.parse.quote(urllib.parse.unquote(u.path)), md5


def file_name(condition: str, version_id: str, title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_title).strip("-")[:70].rstrip("-")
    return f"{condition}_{version_id}_{slug or 'sin-titulo'}.pdf"


def read_manifest(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_manifest(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/data/incoming_originals/Diagnostics")
    ap.add_argument("--per-condition", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    manifest = out / "manifest.csv"
    if not args.dry_run:
        out.mkdir(parents=True, exist_ok=True)
    rows = [r for r in read_manifest(manifest) if (out / r["archivo"]).is_file()]
    known = {r["pmcid"].split(".")[0] for r in rows}
    new = failed = 0

    for condition, query in CONDITIONS.items():
        have = sum(r["condicion"] == condition for r in rows)
        print(f"\n{condition}: {have} ya descargados")
        if have >= args.per_condition:
            continue
        try:
            ids = parse_search(http_get(search_url(query, args.per_condition * 6)))
        except Exception as exc:  # noqa: BLE001
            print(f"  ! ERROR en la busqueda: {type(exc).__name__}: {exc}")
            failed += 1
            continue
        for pmcid in ids:
            if have >= args.per_condition:
                break
            if pmcid in known:
                continue
            time.sleep(0.4)
            try:
                listing = http_get(f"{BUCKET}/?list-type=2&delimiter=/&prefix={pmcid}.")
                versions = parse_versions(listing, pmcid)
                if not versions:
                    print(f"  - {pmcid}: no disponible")
                    continue
                version = versions[0]
                meta = json.loads(http_get(f"{BUCKET}/metadata/{version}.json"))
                reason = rejection(meta)
                if reason:
                    print(f"  - {pmcid}: {reason}")
                    continue
                title = re.sub(r"<[^>]+>|\s+", " ", meta.get("title") or "").strip()
                known.add(pmcid)
                have += 1
                new += 1
                print(f"  + {version}  {title[:90]}")
                if args.dry_run:
                    continue
                try:
                    url, md5 = pdf_location(meta["pdf_url"])
                    pdf = http_get(url)
                    if hashlib.md5(pdf).hexdigest() != md5 or not pdf.startswith(b"%PDF"):
                        raise ValueError("el PDF no coincide con su suma de control")
                    name = file_name(condition, version, title)
                    (out / name).write_bytes(pdf)
                except Exception:
                    have -= 1
                    new -= 1
                    raise
                rows.append({
                    "archivo": name, "sha256": hashlib.sha256(pdf).hexdigest(), "pmcid": version,
                    "doi": meta.get("doi") or "", "titulo": title,
                    "cita": meta.get("citation") or "",
                    "licencia": norm_license(meta["license_code"]), "condicion": condition,
                    "descargado": date.today().isoformat(),
                })
                write_manifest(manifest, rows)
            except Exception as exc:  # noqa: BLE001
                print(f"  ! ERROR {pmcid}: {type(exc).__name__}: {exc}")
                failed += 1

    verb = "Se descargarian" if args.dry_run else "Descargados"
    print(f"\n{verb}: {new}  Con error: {failed}")
    if failed and not new:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
