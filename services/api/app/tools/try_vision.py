"""Prueba un modelo de imagen real con dibujos sinteticos de un fondo de ojo. No es una funcion clinica.

Comprueba que el circuito funcione. Un dibujo no permite medir la calidad: los numeros no dicen nada
sobre pacientes. No acepta archivos, para que nadie analice por error una imagen real.

Uso: python -m app.tools.try_vision [--modelo flair]
"""
import argparse
import io

from PIL import Image, ImageDraw, ImageFilter

from ..config import get_settings
from ..db import get_conn
from ..gateway.policy import TipoDato
from ..vision.contract import Imagen, Modalidad, Similitud, Tarea
from ..vision.service import crear_orquestador

# "a cat" muestra que el modelo tambien puntua textos sin sentido.
TEXTOS = ("normal", "hard exudates", "haemorrhages", "a cat")


def dibujar(lesion: str | None = None) -> bytes:
    """Disco naranja con papila, macula y vasos; 'exudados' agrega manchas claras y 'hemorragias', oscuras."""
    img = Image.new("RGB", (800, 800))
    d = ImageDraw.Draw(img)
    d.ellipse((40, 40, 760, 760), fill=(176, 84, 40))
    d.ellipse((330, 340, 450, 460), fill=(130, 55, 28))  # macula
    for dy in (-1, 1):
        for alto, ancho in ((230, 9), (120, 6)):
            d.line([(590 - 9 * i, 400 + dy * alto * (1 - (1 - i / 55) ** 2)) for i in range(56)], (105, 25, 20), ancho)
    d.ellipse((545, 350, 640, 450), fill=(240, 200, 130))  # papila
    if lesion:
        color, radio = {"exudados": ((250, 235, 150), 9), "hemorragias": ((90, 8, 8), 16)}[lesion]
        for i in range(24):
            x, y = 250 + (i * 97) % 260, 260 + (i * 61) % 290
            d.ellipse((x - radio, y - radio, x + radio, y + radio), fill=color)
    b = io.BytesIO()
    img.filter(ImageFilter.GaussianBlur(2)).save(b, "PNG")
    return b.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="flair")
    args = ap.parse_args()
    s = get_settings().model_copy(update={"vision_models": args.modelo, "vision_mode": "investigacion"})
    orquestador = crear_orquestador(s)
    with get_conn(s) as conn:
        for lesion in (None, "exudados", "hemorragias"):
            imagen = Imagen(dibujar(lesion), Modalidad.FONDO_DE_OJO, "OD", TipoDato.IMAGEN_SINTETICA)
            r, = orquestador.analizar(conn, imagen, Tarea(tipo="similitud", textos=TEXTOS))
            print(f"\nDibujo: {lesion or 'sin lesiones'}  {r.estado}  {r.duracion_ms / 1000:.1f} s"
                  f"{'  (reutilizado)' if r.reutilizado else ''}  {r.motivo or ''}")
            if isinstance(r.salida, Similitud):
                print("\n".join(f"  {v.coseno:+.3f}  {v.texto}" for v in r.salida.valores))
    print("\n" + "\n".join(r.avisos))


if __name__ == "__main__":
    main()
