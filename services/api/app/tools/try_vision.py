"""Prueba un modelo de imagen real con dibujos sinteticos de fondo de ojo o de OCT. No es una funcion clinica.

Comprueba que el circuito funcione. Un dibujo no permite medir la calidad: los numeros no dicen nada
sobre pacientes. No acepta archivos, para que nadie analice por error una imagen real.

Uso: python -m app.tools.try_vision [--modelo flair]
"""
import argparse
import io
import math

from PIL import Image, ImageDraw, ImageFilter

from ..config import get_settings
from ..db import get_conn
from ..gateway.policy import TipoDato
from ..vision.contract import Caracteristicas, Imagen, Modalidad, Similitud, Tarea, TipoSalida
from ..vision.registry import cargar_registro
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


def dibujar_oct(lesion: str | None = None) -> bytes:
    """Capas grises con la depresion de la fovea; 'liquido' agrega huecos oscuros."""
    img = Image.new("RGB", (800, 500), (18, 18, 18))
    d = ImageDraw.Draw(img)
    for capa, gris in enumerate((150, 90, 120, 70, 210)):
        hueco = 60 * (1 - capa / 4)
        d.line([(x, 170 + 32 * capa + hueco * math.exp(-((x - 400) / 90) ** 2)) for x in range(0, 801, 5)],
               (gris,) * 3, 26)
    if lesion:
        for x in (330, 400, 465):
            d.ellipse((x - 28, 225, x + 28, 262), fill=(10, 10, 10))
    b = io.BytesIO()
    img.filter(ImageFilter.GaussianBlur(2)).save(b, "PNG")
    return b.getvalue()


def coseno(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True)) / (math.hypot(*a) * math.hypot(*b))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="flair")
    args = ap.parse_args()
    s = get_settings().model_copy(update={"vision_models": args.modelo, "vision_mode": "investigacion"})
    orquestador = crear_orquestador(s)
    ficha = cargar_registro()[args.modelo]
    es_oct = Modalidad.FONDO_DE_OJO not in ficha.modalidades
    con_textos = TipoSalida.SIMILITUD in {t.tipo for t in ficha.tareas}
    tarea = Tarea(tipo="similitud", textos=TEXTOS) if con_textos else Tarea(tipo="caracteristicas")
    vectores: list[list[float]] = []
    with get_conn(s) as conn:
        for lesion in (None, "liquido") if es_oct else (None, "exudados", "hemorragias"):
            imagen = Imagen((dibujar_oct if es_oct else dibujar)(lesion),
                            Modalidad.OCT if es_oct else Modalidad.FONDO_DE_OJO, "OD", TipoDato.IMAGEN_SINTETICA)
            r, = orquestador.analizar(conn, imagen, tarea)
            print(f"\nDibujo: {lesion or 'sin lesiones'}  {r.estado}  {r.duracion_ms / 1000:.1f} s"
                  f"{'  (reutilizado)' if r.reutilizado else ''}  {r.motivo or ''}")
            if isinstance(r.salida, Similitud):
                print("\n".join(f"  {v.coseno:+.3f}  {v.texto}" for v in r.salida.valores))
            if isinstance(r.salida, Caracteristicas):
                v = [float(x) for x in conn.execute("SELECT vector::text FROM ai.vision_runs WHERE id = %s",
                                                    (r.run_id,)).fetchone()[0].strip("[]").split(",")]
                vectores.append(v)
                print(f"  vector de {r.salida.dimension} numeros, norma {math.hypot(*v):.2f}, "
                      f"coseno con el dibujo sin lesiones {coseno(v, vectores[0]):.4f}")
    print("\n" + "\n".join(r.avisos))


if __name__ == "__main__":
    main()
