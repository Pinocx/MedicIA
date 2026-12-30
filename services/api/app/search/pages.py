"""Imagen de la pagina original de una cita, para que el medico la compruebe (RF-15).

El PDF sale del MinIO local y se guarda un tiempo en el disco del contenedor: hay libros de cientos
de megas. Nada se envia afuera.
"""
import hashlib
import io
import os
import tempfile
import threading
from pathlib import Path

import pypdfium2 as pdfium

CARPETA = Path(tempfile.gettempdir()) / "medic-ia-paginas"
MAX_LIBROS = 4
ANCHO = 1400  # pixeles
_turno = threading.Lock()  # PDFium no admite uso simultaneo


class OriginalAlterado(RuntimeError):
    pass


def _obtener(client, bucket: str, clave: str, sha256: str) -> Path:
    destino = CARPETA / f"{sha256}.pdf"
    if destino.is_file():
        os.utime(destino)
        return destino
    CARPETA.mkdir(parents=True, exist_ok=True)
    # Quedan los usados mas recientemente, mas el que se esta por copiar.
    guardados = sorted(CARPETA.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
    for viejo in guardados[MAX_LIBROS - 1:]:
        viejo.unlink(missing_ok=True)
    parcial, suma = destino.with_suffix(".parcial"), hashlib.sha256()
    r = client.get_object(bucket, clave)
    try:
        with parcial.open("wb") as f:
            for bloque in iter(lambda: r.read(1 << 20), b""):
                suma.update(bloque)
                f.write(bloque)
    finally:
        r.close()
        r.release_conn()
    if suma.hexdigest() != sha256:
        parcial.unlink()
        raise OriginalAlterado("el PDF guardado no coincide con el original")
    parcial.replace(destino)
    return destino


def dibujar_pagina(client, bucket: str, clave: str, sha256: str, pagina: int) -> bytes:
    """JPEG de una pagina, contada desde 1 como en las citas."""
    with _turno:
        with pdfium.PdfDocument(str(_obtener(client, bucket, clave, sha256))) as doc:
            hoja = doc[pagina - 1]
            imagen = hoja.render(scale=ANCHO / max(hoja.get_width(), 1)).to_pil().convert("RGB")
            b = io.BytesIO()
            imagen.save(b, "JPEG", quality=85)
    return b.getvalue()
