"""Control de las imagenes de un caso antes de guardarlas (MIA-14).

Que el caso diga ser sintetico no prueba que la imagen lo sea: solo se admiten las que figuran en
'imagenes/SHA256SUMS', que crea app.tools.draw_case_images (ADR-0002). La calidad clinica no se evalua.
"""
import hashlib
import io
import re
import subprocess
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .schema import CasoConfirmado, ImagenCaso

MAX_BYTES = 20_000_000
CASOS = Path("/data/synthetic/casos")
LADO = (224, 6000)
FORMATOS = {".png": ("PNG", "image/png"), ".jpg": ("JPEG", "image/jpeg"), ".jpeg": ("JPEG", "image/jpeg")}
# Bloques PNG que solo describen la imagen; los de texto, fecha, EXIF o privados se rechazan.
PNG_ADMITIDOS = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"sBIT", b"pHYs", b"bKGD"}


class ImagenRechazada(ValueError):
    pass


@dataclass(frozen=True)
class ImagenControlada:
    dato: ImagenCaso
    contenido: bytes
    sha256: str
    tipo: str

    @property
    def clave(self) -> str:
        return f"casos/{self.sha256}.{'png' if self.tipo == 'image/png' else 'jpg'}"


def sumas_admitidas(root: Path) -> dict[str, str]:
    """SHA-256 de cada dibujo admitido y su nombre."""
    lista = root / "imagenes" / "SHA256SUMS"
    return dict(re.findall(r"^([0-9a-f]{64})  (\S+)", lista.read_text(encoding="utf-8"), re.M)) if lista.is_file() else {}


def _solo_pixeles(b: bytes, img: Image.Image) -> bool:
    """Sin metadatos ni datos agregados al final."""
    if img.format == "JPEG":
        return b.endswith(b"\xff\xd9") and all(n in {"APP0", "APP14"} for n, _ in img.applist)
    i = 8
    while i + 12 <= len(b):
        tipo = b[i + 4:i + 8]
        if tipo not in PNG_ADMITIDOS:
            return False
        i += 12 + int.from_bytes(b[i:i + 4], "big")
        if tipo == b"IEND":
            return i == len(b)
    return False


def tiene_texto(b: bytes) -> bool:
    """Texto visible, como un nombre o una fecha. El OCR puede no ver letra pequena o borrosa."""
    r = subprocess.run(["tesseract", "-", "-", "--psm", "11", "-l", "eng", "tsv"], input=b, capture_output=True, timeout=60)
    if r.returncode:
        raise ImagenRechazada("no se pudo comprobar si tiene texto")
    for linea in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        c = linea.split("\t")
        if len(c) == 12 and float(c[10]) >= 60 and re.search(r"\w{3}", c[11]):
            return True
    return False


def controlar(b: bytes, extension: str) -> str:
    """Devuelve el tipo de contenido o lanza ImagenRechazada."""
    formato, tipo = FORMATOS[extension.lower()]
    if not 0 < len(b) <= MAX_BYTES:
        raise ImagenRechazada("tamano de archivo no admitido")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(b), formats=[formato]) as img:
                if not all(LADO[0] <= x <= LADO[1] for x in img.size):
                    raise ImagenRechazada(f"cada lado debe medir entre {LADO[0]} y {LADO[1]} pixeles")
                img.load()
                limpia = _solo_pixeles(b, img)
    except ImagenRechazada:
        raise
    except Exception:  # noqa: BLE001  Pillow lanza errores muy variados con archivos rotos
        raise ImagenRechazada("no es una imagen valida del formato que indica su nombre") from None
    if not limpia:
        raise ImagenRechazada("tiene metadatos o datos agregados")
    if tiene_texto(b):
        raise ImagenRechazada("tiene texto visible")
    return tipo


def nombre_admitido(root: Path, sha: str, ojo: str) -> str:
    """Nombre del dibujo de la lista. No abre el archivo: uno ajeno podria ser de un paciente."""
    nombre = sumas_admitidas(root).get(sha)
    if nombre is None:
        raise ImagenRechazada("No es uno de los dibujos sintéticos del proyecto. Las fotos de pacientes no se admiten")
    del_nombre = Path(nombre).stem[-2:]
    if del_nombre in ("OD", "OI") and del_nombre != ojo:
        raise ImagenRechazada(f"Ese dibujo es del otro ojo ({del_nombre})")
    return nombre


def leer_dibujo(root: Path, sha: str, ojo: str) -> ImagenControlada:
    """Un dibujo de fondo de ojo de la lista, leido de la carpeta del proyecto."""
    ruta = root / "imagenes" / nombre_admitido(root, sha, ojo)
    b = ruta.read_bytes() if ruta.is_file() else b""
    if hashlib.sha256(b).hexdigest() != sha:
        raise ImagenRechazada("El dibujo no está en la carpeta del proyecto o cambió")
    return ImagenControlada(ImagenCaso(archivo=f"imagenes/{ruta.name}", modalidad="fondo_de_ojo", ojo=ojo), b, sha,
                            controlar(b, ruta.suffix))


def leer_imagenes(caso: CasoConfirmado, root: Path) -> list[ImagenControlada]:
    admitidas = sumas_admitidas(root) if caso.imagenes else {}
    salida: list[ImagenControlada] = []
    for n, dato in enumerate(caso.imagenes, 1):
        try:
            ruta = (root / dato.archivo).resolve()
            if not ruta.is_relative_to(root.resolve()) or not ruta.is_file():
                raise ImagenRechazada("no se encuentra el archivo")
            if ruta.stat().st_size > MAX_BYTES:
                raise ImagenRechazada("tamano de archivo no admitido")
            b = ruta.read_bytes()
            sha = hashlib.sha256(b).hexdigest()
            if sha not in admitidas:
                raise ImagenRechazada("no figura en la lista de imagenes sinteticas")
            if any(i.sha256 == sha for i in salida):
                raise ImagenRechazada("es igual a otra del mismo caso")
            salida.append(ImagenControlada(dato, b, sha, controlar(b, ruta.suffix)))
        except ImagenRechazada as exc:
            raise ImagenRechazada(f"imagen {n}: {exc}") from None
    return salida
