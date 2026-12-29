"""Etapa 01 / paso 1: registra originales (sha256 -> MinIO 'originals' + ingest.documents).

Uso (dentro del contenedor):
    python -m app.ingest.register --dry-run
    python -m app.ingest.register

Termina con codigo 1 si fallo algun documento.
"""
import argparse
import csv
import json
from pathlib import Path

import psycopg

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


def registrar(conn: psycopg.Connection, client, s, root: Path, cfg: dict,
              dry_run: bool = False) -> dict[str, int]:
    """Un fallo no detiene el resto. Dos copias del mismo archivo son un solo documento."""
    total = {"nuevos": 0, "existentes": 0, "con error": 0}
    open_access = load_open_access(root)
    vistos = set()
    for p in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"):
        rel = str(p.relative_to(root)).replace("\\", "/")
        try:
            digest = sha256_of(p)
            meta = classify(rel, cfg)
            if digest in open_access:
                meta["rights_status"] = "open_access"
            tag = f"{meta['source_kind']}/{meta['doc_profile']}"
            if digest in vistos:
                print(f"  = {'copia':<22} {rel}")
                total["existentes"] += 1
                continue
            vistos.add(digest)

            if conn.execute("SELECT 1 FROM ingest.documents WHERE sha256 = %s", (digest,)).fetchone():
                if not dry_run:
                    # Los derechos no se tocan: pudieron revisarse a mano.
                    conn.execute("UPDATE ingest.documents SET source_kind = %s, doc_profile = %s, "
                                 "updated_at = now() WHERE sha256 = %s",
                                 (meta["source_kind"], meta["doc_profile"], digest))
                    conn.commit()
                print(f"  = {tag:<22} {rel}")
                total["existentes"] += 1
                continue

            if not dry_run:
                key = f"{digest}.pdf"
                client.fput_object(s.minio_bucket_originals, key, str(p), content_type="application/pdf")
                conn.execute(
                    """
                    INSERT INTO ingest.documents
                        (source_kind, doc_profile, original_object_key, sha256,
                         source_path, size_bytes, is_synthetic, rights_status)
                    VALUES (%s, %s, %s, %s, %s, %s, false, %s)
                    ON CONFLICT (sha256) DO NOTHING
                    """,
                    (meta["source_kind"], meta["doc_profile"], key, digest, rel,
                     p.stat().st_size, meta["rights_status"]))
                conn.commit()
            print(f"  + {tag:<22} {rel}")
            total["nuevos"] += 1
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            print(f"  ! ERROR {rel}: {type(exc).__name__}: {exc}")
            total["con error"] += 1
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/data/incoming_originals")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    s = get_settings()
    cfg = json.loads(RULES_PATH.read_text(encoding="utf-8-sig"))
    root = Path(args.root)
    print(f"PDFs en {root}{'  [DRY RUN]' if args.dry_run else ''}\n")
    with get_conn(s) as conn:
        total = registrar(conn, get_client(s, fast=False), s, root, cfg, args.dry_run)
    print("\n" + "  ".join(f"{k.capitalize()}: {v}" for k, v in total.items()))
    if total["con error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
