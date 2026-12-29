"""Etapa 01 / paso 2: OCR de PDFs sin (o con poca) capa de texto.
Lee /reports/inventory.csv, deja el resultado en MinIO (normalized/<sha256>/ocr.pdf)
y guarda el estado en ingest.documents.ocr_status.

Uso (dentro del contenedor):
    python -m app.ingest.ocr --dry-run
    python -m app.ingest.ocr --jobs 4

Termina con codigo 1 si fallo algun documento.
"""
import argparse
import csv
import subprocess
import tempfile
from pathlib import Path

import psycopg
from minio.error import S3Error

from ..config import get_settings
from ..db import get_conn
from ..storage import get_client


def object_exists(client, bucket: str, key: str) -> bool:
    try:
        client.stat_object(bucket, key)
        return True
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject"}:
            return False
        raise


def ejecutar_ocr(origen: Path, destino: Path, jobs: int) -> None:
    subprocess.run(["ocrmypdf", "--skip-text", "--output-type", "pdf", "-l", "spa+eng",
                    "--jobs", str(jobs), str(origen), str(destino)], check=True)


def marcar(conn: psycopg.Connection, sha: str, estado: str) -> None:
    conn.execute("UPDATE ingest.documents SET ocr_status = %s, updated_at = now() "
                 "WHERE sha256 = %s AND ocr_status <> %s", (estado, sha, estado))
    conn.commit()


def procesar(conn: psycopg.Connection, client, s, filas: list[dict], root: Path, jobs: int = 4,
             dry_run: bool = False) -> dict[str, int]:
    """filas: el inventario completo. Un fallo no detiene el resto."""
    total = {"procesados": 0, "ya existian": 0, "sin registrar": 0, "con error": 0}
    registrados = {f[0] for f in conn.execute("SELECT sha256 FROM ingest.documents")}
    conn.commit()
    vistos = set()
    for r in filas:
        sha = r["sha256"]
        if not sha or sha in vistos or r["text_layer"] not in {"yes", "partial", "none"}:
            continue
        vistos.add(sha)
        if r["text_layer"] == "yes":
            if not dry_run:
                marcar(conn, sha, "not_needed")
            continue

        label = f"{r['pages']:>4} pag  {r['path']}"
        if sha not in registrados:
            # Sin registro, el resultado quedaria huerfano en MinIO.
            print(f"  - sin registrar  {label}")
            total["sin registrar"] += 1
            continue
        try:
            key = f"{sha}/ocr.pdf"
            if object_exists(client, s.minio_bucket_normalized, key):
                print(f"  = ya procesado  {label}")
                if not dry_run:
                    marcar(conn, sha, "done")
                total["ya existian"] += 1
                continue
            if dry_run:
                print(f"  + {label}")
                continue
            print(f"  > OCR {label}", flush=True)
            marcar(conn, sha, "pending")
            with tempfile.TemporaryDirectory() as tmp:
                dst = Path(tmp) / "ocr.pdf"
                ejecutar_ocr(root / r["path"], dst, jobs)
                client.fput_object(s.minio_bucket_normalized, key, str(dst), content_type="application/pdf")
            marcar(conn, sha, "done")
            print(f"  + listo         {r['path']}")
            total["procesados"] += 1
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            codigo = f" (codigo {exc.returncode})" if isinstance(exc, subprocess.CalledProcessError) else ""
            print(f"  ! ERROR {type(exc).__name__}{codigo}  {r['path']}")
            if not dry_run:
                marcar(conn, sha, "failed")
            total["con error"] += 1
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="/reports/inventory.csv")
    ap.add_argument("--root", default="/data/incoming_originals")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    s = get_settings()
    with open(args.inventory, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))
    necesitan = sum(r["text_layer"] in {"none", "partial"} for r in filas)
    print(f"{necesitan} documentos para OCR{'  [DRY RUN]' if args.dry_run else ''}\n")
    with get_conn(s) as conn:
        total = procesar(conn, get_client(s, fast=False), s, filas, Path(args.root), args.jobs, args.dry_run)
    print("\n" + "  ".join(f"{k.capitalize()}: {v}" for k, v in total.items()))
    if total["con error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
