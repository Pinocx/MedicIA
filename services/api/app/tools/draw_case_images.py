"""Dibuja las imagenes de los casos sinteticos y su lista de sumas. Ninguna procede de una persona.

Uso: python -m app.tools.draw_case_images CARPETA   # copiar despues en data/synthetic/casos/imagenes/
"""
import hashlib
import io
import sys
from pathlib import Path

from PIL import Image, ImageOps

from .try_vision import dibujar

# (nombre, lesion, ojo). dibujar() hace un ojo derecho: el izquierdo es su espejo.
DIBUJOS = (("CASO-SYN-0005-OD.png", "hemorragias", "OD"), ("CASO-SYN-0011-OD.png", None, "OD"),
           ("CASO-SYN-0011-OI.png", None, "OI"))


def crear(lesion: str | None, ojo: str) -> bytes:
    with Image.open(io.BytesIO(dibujar(lesion))) as img:
        b = io.BytesIO()
        (ImageOps.mirror(img) if ojo == "OI" else img).save(b, "PNG", optimize=True)
    return b.getvalue()


def main() -> None:
    carpeta = Path(sys.argv[1])
    carpeta.mkdir(parents=True, exist_ok=True)
    lineas = []
    for nombre, lesion, ojo in DIBUJOS:
        b = crear(lesion, ojo)
        (carpeta / nombre).write_bytes(b)
        lineas.append(f"{hashlib.sha256(b).hexdigest()}  {nombre}\n")
    (carpeta / "SHA256SUMS").write_text("".join(lineas), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
