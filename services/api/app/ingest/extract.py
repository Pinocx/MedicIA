"""Etapa 01 / paso 3: texto de cada pagina hacia ingest.pages (MIA-03).

Lee de MinIO la version con OCR, si existe, o el original. Todo es local.

Uso (dentro del contenedor):
    python -m app.ingest.extract --dry-run
    python -m app.ingest.extract
    python -m app.ingest.extract --include-personal-use   # tras confirmar los derechos
"""
import argparse
import re
import tempfile
from pathlib import Path

import psycopg
import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdf.errors import LimitReachedError

from ..config import get_settings
from ..db import get_conn
from ..storage import get_client
from .ocr import object_exists

DERECHOS_CONFIRMADOS = ["open_access", "licensed"]


def limpiar(texto: str) -> str:
    """Unifica saltos de linea y quita caracteres de control y sustitutos sueltos."""
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", texto).encode("utf-8", "ignore").decode("utf-8").strip()


def leer_con_pdfium(path: Path, indice: int) -> str:
    """Texto de una pagina con PDFium. Marca con U+0002 el guion de fin de linea."""
    with pdfium.PdfDocument(str(path)) as doc:
        return doc[indice].get_textpage().get_text_bounded()


def leer_paginas(path: Path) -> list[str]:
    """Un texto por pagina; las vacias se conservan para no alterar la numeracion.

    Si falla una pagina falla el documento: una ausencia silenciosa pareceria
    una pagina sin texto. Las paginas con dibujos vectoriales enormes superan el
    limite de seguridad de pypdf: solo esas se leen con PDFium.
    """
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        reader.decrypt("")
    paginas = []
    for i, pagina in enumerate(reader.pages):
        try:
            texto = pagina.extract_text() or ""
        except LimitReachedError:
            texto = leer_con_pdfium(path, i)
        paginas.append(limpiar(texto))
    return paginas


def pendientes(conn: psycopg.Connection, derechos: list[str], force: bool = False) -> list[tuple]:
    return conn.execute(
        "SELECT id, sha256, original_object_key, source_path FROM ingest.documents d "
        "WHERE rights_status = ANY(%s) AND stage <> 'rejected' AND source_kind <> 'clinical_record' "
        "AND (%s OR NOT EXISTS (SELECT 1 FROM ingest.pages p WHERE p.document_id = d.id) "
        # El OCR llego despues de extraer: el texto guardado quedo viejo.
        "OR (ocr_status = 'done' AND EXISTS (SELECT 1 FROM ingest.pages p "
        "WHERE p.document_id = d.id AND p.text_source = 'original'))) "
        "ORDER BY source_path", (derechos, force)).fetchall()


def guardar_paginas(conn: psycopg.Connection, document_id, paginas: list[str], origen: str) -> None:
    """Reemplaza el texto del documento en una sola transaccion."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM ingest.pages WHERE document_id = %s", (document_id,))
        cur.executemany(
            "INSERT INTO ingest.pages (document_id, page_number, text, text_source) VALUES (%s, %s, %s, %s)",
            [(document_id, n, t, origen) for n, t in enumerate(paginas, 1)])
        # El texto nuevo aun no se ha revisado ni indexado.
        cur.execute("UPDATE ingest.documents SET stage = 'normalized', pii_status = 'pending', "
                    "updated_at = now() WHERE id = %s", (document_id,))


def procesar(conn: psycopg.Connection, client, s, docs: list[tuple]) -> dict[str, int]:
    total = {"extraidos": 0, "sin texto": 0, "con error": 0}
    for document_id, sha, original_key, ruta in docs:
        try:
            ocr_key = f"{sha}/ocr.pdf"
            con_ocr = object_exists(client, s.minio_bucket_normalized, ocr_key)
            bucket, key = ((s.minio_bucket_normalized, ocr_key) if con_ocr
                           else (s.minio_bucket_originals, original_key))
            with tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp) / "doc.pdf"
                client.fget_object(bucket, key, str(local))
                paginas = leer_paginas(local)
            if not any(paginas):
                total["sin texto"] += 1
                print(f"  - sin texto, necesita OCR  {ruta}")
                continue
            guardar_paginas(conn, document_id, paginas, "ocr" if con_ocr else "original")
            conn.commit()
            total["extraidos"] += 1
            vacias = paginas.count("")
            print(f"  + {len(paginas):>4} pag{f' ({vacias} vacias)' if vacias else ''}  {ruta}", flush=True)
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            total["con error"] += 1
            print(f"  ! ERROR {ruta}: {type(exc).__name__}")
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="vuelve a extraer los ya procesados")
    ap.add_argument("--include-personal-use", action="store_true",
                    help="incluye fuentes 'personal_use'; confirma antes sus derechos")
    args = ap.parse_args()

    s = get_settings()
    derechos = DERECHOS_CONFIRMADOS + (["personal_use"] if args.include_personal_use else [])
    with get_conn(s) as conn:
        docs = pendientes(conn, derechos, args.force)
        conn.commit()
        print(f"{len(docs)} documentos por extraer{'  [DRY RUN]' if args.dry_run else ''}\n")
        if args.dry_run:
            for d in docs:
                print(f"  + {d[3]}")
            return
        total = procesar(conn, get_client(s, fast=False), s, docs)
    print("\n" + "  ".join(f"{k.capitalize()}: {v}" for k, v in total.items()))
    if total["con error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
