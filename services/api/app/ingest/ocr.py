"""Etapa 01 / paso 2: OCR de PDFs sin (o con poca) capa de texto.
Lee /reports/inventory.csv y deja el resultado en MinIO: normalized/<sha256>/ocr.pdf

Uso (dentro del contenedor):
    python -m app.ingest.ocr --dry-run
    python -m app.ingest.ocr --jobs 4
"""
import argparse
import csv
import subprocess
import tempfile
from pathlib import Path

from minio.error import S3Error

from ..config import get_settings
from ..storage import get_client


def object_exists(client, bucket: str, key: str) -> bool:
    try:
        client.stat_object(bucket, key)
        return True
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject"}:
            return False
        raise


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default="/reports/inventory.csv")
    ap.add_argument("--root", default="/data/incoming_originals")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    s = get_settings()
    root = Path(args.root)
    with open(args.inventory, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f)
                if r["text_layer"] in {"none", "partial"} and r["sha256"]]
    print(f"{len(rows)} documentos para OCR{'  [DRY RUN]' if args.dry_run else ''}\n")

    client = get_client(s, fast=False)
    done = skipped = failed = 0

    for r in rows:
        key = f"{r['sha256']}/ocr.pdf"
        label = f"{r['pages']:>4} pag  {r['path']}"
        if object_exists(client, s.minio_bucket_normalized, key):
            print(f"  = ya procesado  {label}")
            skipped += 1
            continue
        if args.dry_run:
            print(f"  + {label}")
            continue

        print(f"  > OCR {label}", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "ocr.pdf"
            cmd = [
                "ocrmypdf", "--skip-text", "--output-type", "pdf",
                "-l", "spa+eng", "--jobs", str(args.jobs),
                str(root / r["path"]), str(dst),
            ]
            result = subprocess.run(cmd)
            if result.returncode != 0:
                print(f"  ! ERROR (codigo {result.returncode})  {r['path']}")
                failed += 1
                continue
            client.fput_object(
                s.minio_bucket_normalized, key, str(dst), content_type="application/pdf"
            )
            print(f"  + listo         {r['path']}")
            done += 1

    print(f"\nProcesados: {done}  Ya existian: {skipped}  Con error: {failed}")


if __name__ == "__main__":
    main()