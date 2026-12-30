"""Control de calidad de una imagen antes de analizarla (RF-07). Reglas simples, sin IA.

Detecta fotos claramente inservibles. Que una foto pase NO significa que alcance para diagnosticar.
Los limites se fijaron con dibujos sinteticos; las fotos publicas solo se usan para evaluarlos (ADR-0009).
"""
import io
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageFilter, ImageStat

from .contract import Modalidad

VERSION = "calidad-1"
# Pixeles del lado menor: la entrada de FLAIR y la de VisionFM.
LADO_MINIMO = {Modalidad.FONDO_DE_OJO: 512, Modalidad.OCT: 224}
OSCURA, CLARA = 35, 225  # brillo medio del centro, de 0 a 255
NITIDEZ_MINIMA = 0.02  # detalle fino del centro en relacion con su brillo
ROJO_MINIMO = 1.15  # una foto en color del fondo de ojo tiene mas rojo que azul
CONTRASTE_OCT = 8  # una OCT sin capas visibles es casi uniforme


@dataclass(frozen=True)
class Medidas:
    lado: int
    brillo: float
    nitidez: float
    rojo: float
    contraste: float


def medir(contenido: bytes) -> Medidas:
    """Lanza ValueError si no se puede leer."""
    try:
        return _abrir_y_medir(contenido)
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("la imagen no se puede leer") from exc


def _abrir_y_medir(contenido: bytes) -> Medidas:
    with Image.open(io.BytesIO(contenido), formats=("PNG", "JPEG")) as img:
        lado = min(img.size)
        img.draft("RGB", (1024, 1024))
        return medir_imagen(img.convert("RGB"), lado)


def medir_imagen(img: Image.Image, lado: int) -> Medidas:
    """'lado': el menor de la foto original, que puede haberse reducido."""
    chica = img.copy()
    chica.thumbnail((512, 512), Image.Resampling.BOX)
    ancho, alto = chica.size
    # Mitad central: evita el borde negro de las fotos de fondo de ojo.
    centro = chica.crop((ancho // 4, alto // 4, ancho - ancho // 4, alto - alto // 4))
    r, _, b = ImageStat.Stat(centro).mean
    gris = centro.convert("L")
    e = ImageStat.Stat(gris)
    detalle = ImageStat.Stat(ImageChops.difference(gris, gris.filter(ImageFilter.GaussianBlur(3)))).rms[0]
    return Medidas(lado, e.mean[0], detalle / max(e.mean[0], 1), r / max(b, 1), e.stddev[0])


# No cumplieron el criterio del ADR-0009: rechazan demasiadas fotos utiles o dejan pasar las malas.
SIN_APROBAR = {"esta borrosa", "esta demasiado clara"}


def motivo_de_rechazo(contenido: bytes, modalidad: Modalidad) -> str | None:
    """Solo con las reglas aprobadas. None no significa que la foto sea buena."""
    try:
        graves = [p for p in problemas(medir(contenido), modalidad) if p not in SIN_APROBAR]
    except ValueError as exc:
        return str(exc)
    return f"la imagen {' y '.join(graves)}" if graves else None


def problemas(m: Medidas, modalidad: Modalidad) -> list[str]:
    """Por que no se deberia analizar. Vacio: no se encontro un problema evidente."""
    r = []
    if m.lado < LADO_MINIMO[modalidad]:
        r.append("es demasiado chica")
    if modalidad is Modalidad.OCT:
        if m.contraste < CONTRASTE_OCT:
            r.append("casi no tiene contraste")
        return r
    if m.brillo < OSCURA:
        r.append("esta demasiado oscura")
    elif m.brillo > CLARA:
        r.append("esta demasiado clara")
    if m.nitidez < NITIDEZ_MINIMA:
        r.append("esta borrosa")
    if m.rojo < ROJO_MINIMO:
        r.append("no parece una foto en color del fondo de ojo")
    return r
