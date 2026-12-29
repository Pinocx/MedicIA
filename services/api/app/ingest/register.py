"""Etapa 01 / paso 1: registra originales (sha256 -> MinIO 'originals' + ingest.documents).

Uso (dentro del contenedor):
    python -m app.ingest.register --dry-run
    python -m app.ingest.register
"""
import argparse
import csv
import json
from pathlib import Path

from ..config import get_settings
from ..db import get_conn
from ..storage import get_client
from ..tools.inventory_pdfs import sha256_of

RULES_PATH = Path(__file__).with_name("source_rules.json")


def classify(rel_path: str, cfg: dict) -> dict:
    result = dict(cfg["default"])
    for rule in cfg["rules"]:
        if rule["match"].lower() in rel_path.lower():
            result.update({k: v for k, v in rule.items() if k != "match"})
            break
    if result["source_kind"] == "clinical_record":
        raise ValueError("Las historias clinicas reales no se registran (solo sinteticas).")
    return result


def load_open_access(root: Path) -> set[str]:
    """SHA-256 de los PDF cuya licencia abierta comprobo fetch_case_reports."""
    manifest = root / "Diagnostics" / "manifest.csv"
    if not manifest.exists():
        return set()
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        return {r["sha256"] for r in csv.DictReader(f) if r["licencia"] in {"CC BY", "CC0"}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/data/incoming_originals")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    s = get_settings()
    cfg = json.loads(RULES_PATH.read_text(encoding="utf-8-sig"))
    root = Path(args.root)
    pdfs = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    print(f"{len(pdfs)} PDFs en {root}{'  [DRY RUN]' if args.dry_run else ''}\n")

    open_access = load_open_access(root)
    client = get_client(s, fast=False)
    new = existing = failed = 0

    with get_conn(s) as conn:
        for p in pdfs:
            rel = str(p.relative_to(root)).replace("\\", "/")
            try:
                digest = sha256_of(p)
                meta = classify(rel, cfg)
                if digest in open_access:
                    meta["rights_status"] = "open_access"
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM ingest.documents WHERE sha256 = %s", (digest,))
                    is_known = cur.fetchone() is not None

                tag = f"{meta['source_kind']}/{meta['doc_profile']}"
                if is_known:
                    if not args.dry_run:
                        with conn.cursor() as cur:
                            cur.execute(
                                "UPDATE ingest.documents SET source_kind = %s, doc_profile = %s, "
                                "updated_at = now() WHERE sha256 = %s",
                                (meta["source_kind"], meta["doc_profile"], digest),
                            )
                        conn.commit()
                    print(f"  = {tag:<22} {rel}")
                    existing += 1
                    continue

                if args.dry_run:
                    print(f"  + {tag:<22} {rel}")
                    new += 1
                    continue

                key = f"{digest}.pdf"
                client.fput_object(
                    s.minio_bucket_originals, key, str(p), content_type="application/pdf"
                )
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ingest.documents
                            (source_kind, doc_profile, original_object_key, sha256,
                             source_path, size_bytes, is_synthetic, rights_status)
                        VALUES (%s, %s, %s, %s, %s, %s, false, %s)
                        ON CONFLICT (sha256) DO NOTHING
                        """,
                        (meta["source_kind"], meta["doc_profile"], key, digest, rel,
                         p.stat().st_size, meta["rights_status"]),
                    )
                conn.commit()
                print(f"  + {tag:<22} {rel}")
                new += 1
            except Exception as exc:  # noqa: BLE001
                conn.rollback()
                print(f"  ! ERROR {rel}: {type(exc).__name__}: {exc}")
                failed += 1

    print(f"\nNuevos: {new}  Reclasificados/existentes: {existing}  Con error: {failed}")


if __name__ == "__main__":
    main()