"""Evalua el control de calidad con los conjuntos publicos del ADR-0009, sin ajustarlo con ellos.

Cuenta cuantas fotos originales rechaza y cuantas detecta al arruinarlas a proposito.
Uso: python -m app.tools.evaluate_quality --conjunto hygd|idrid
"""
import argparse
import csv
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from ..vision.contract import Modalidad
from ..vision.quality import VERSION, medir_imagen, problemas
from .evaluate_vectors import leer_idrid
from .evaluate_vision import CARPETA, CONJUNTOS, leer_hygd

# Arreglo -> (como se arruina, problema que debe avisar)
DANOS = {
    "borrosa": (lambda x: x.filter(ImageFilter.GaussianBlur(max(x.size) * 0.02)), "borrosa"),
    "oscura": (lambda x: ImageEnhance.Brightness(x).enhance(0.2), "oscura"),
    "clara": (lambda x: ImageEnhance.Brightness(x).enhance(5), "clara"),
    "sin_color": (lambda x: x.convert("L").convert("RGB"), "color"),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conjunto", choices=("hygd", "idrid"), required=True)
    args = ap.parse_args()
    originales: dict[str, list[str]] = {}
    detectadas = dict.fromkeys(DANOS, 0)
    with zipfile.ZipFile(CARPETA / CONJUNTOS[args.conjunto].archivo) as z:
        rutas = [r for r, _ in (leer_hygd(z) if args.conjunto == "hygd" else leer_idrid(z)[0])]
        for ruta in rutas:
            with Image.open(io.BytesIO(z.read(ruta)), formats=("PNG", "JPEG")) as img:
                lado = min(img.size)
                img.draft("RGB", (1024, 1024))
                foto = img.convert("RGB")
            originales[ruta] = problemas(medir_imagen(foto, lado), Modalidad.FONDO_DE_OJO)
            foto.thumbnail((1024, 1024), Image.Resampling.BOX)
            for nombre, (arruinar, aviso) in DANOS.items():
                avisos = problemas(medir_imagen(arruinar(foto), lado), Modalidad.FONDO_DE_OJO)
                detectadas[nombre] += any(aviso in a for a in avisos)
        n = len(rutas)
        motivos: dict[str, int] = {}
        for p in originales.values():
            for x in p:
                motivos[x] = motivos.get(x, 0) + 1
        informe = {"conjunto": args.conjunto, "version": VERSION, "fotos": n,
                   "originales_rechazadas": round(sum(map(bool, originales.values())) / n, 3), "motivos": motivos,
                   "danos_detectados": {k: round(v / n, 3) for k, v in detectadas.items()}}
        if args.conjunto == "hygd":
            etiquetas = next(x for x in z.namelist() if x.endswith("/Labels.csv"))
            puntaje = {f["Image Name"].strip(): float(f["Quality Score"])
                       for f in csv.DictReader(io.StringIO(z.read(etiquetas).decode("utf-8-sig")))}
            grupos = {"menos_de_4": lambda x: x < 4, "de_4_a_6": lambda x: 4 <= x < 6, "6_o_mas": lambda x: x >= 6}
            informe["rechazadas_segun_puntaje_de_los_autores"] = {
                k: f"{sum(bool(originales[r]) for r in rutas if g(puntaje[Path(r).name]))} de "
                   f"{sum(g(puntaje[Path(r).name]) for r in rutas)}" for k, g in grupos.items()}
    texto = json.dumps(informe, ensure_ascii=False, indent=2)
    Path(f"/reports/evaluacion-calidad-{args.conjunto}.json").write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
