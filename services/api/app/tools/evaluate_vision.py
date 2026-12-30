"""Mide un modelo de imagen con el conjunto publico IDRiD (ADR-0009). No es una funcion clinica.

Unica ruta que lee imagenes de pacientes: solo ese archivo, sin descomprimirlo, sin base de datos
y con resultados agregados. El orquestador y el gateway las siguen bloqueando.

Uso: python -m app.tools.evaluate_vision [--modelo flair] [--limite 5]
"""
import argparse
import csv
import hashlib
import io
import json
import random
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from ..config import get_settings
from ..gateway.policy import TipoDato
from ..vision.adapters import crear_adaptadores
from ..vision.contract import Imagen, Modalidad, Tarea
from ..vision.registry import cargar_registro

ZIP = Path("/data/eval_images/B. Disease Grading.zip")
# Nombres de clase que publican los autores de FLAIR, del grado 0 al 4. No se ajustan (ADR-0009).
TEXTOS = ("no diabetic retinopathy", "mild diabetic retinopathy", "moderate diabetic retinopathy",
          "severe diabetic retinopathy", "proliferative diabetic retinopathy")
MINIMO = 0.70
MAX_IMAGEN = 30_000_000


def leer_prueba(z: zipfile.ZipFile) -> list[tuple[str, int]]:
    """(ruta dentro del ZIP, grado) de las imagenes de prueba. Falla si falta o sobra alguna."""
    archivos = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n]
    etiquetas = [n for n in archivos if n.lower().endswith(".csv") and "testing" in n.lower()]
    imagenes = {PurePosixPath(n).stem: n for n in archivos
                if n.lower().endswith(".jpg") and "testing set" in n.lower()}
    if len(etiquetas) != 1 or not imagenes:
        raise ValueError("el archivo no tiene la estructura esperada de IDRiD")
    texto = z.read(etiquetas[0]).decode("utf-8-sig")
    grados = {}
    for fila in csv.DictReader(io.StringIO(texto)):
        nombre = (fila.get("Image name") or "").strip()
        if nombre:
            grados[nombre] = int(fila["Retinopathy grade"])
    if set(grados) != set(imagenes) or not set(grados.values()) <= set(range(5)):
        raise ValueError("las etiquetas no coinciden con las imagenes")
    return [(imagenes[n], grados[n]) for n in sorted(grados)]


def auroc(positivos: list[float], negativos: list[float]) -> float:
    """Probabilidad de que un positivo puntue mas que un negativo; el empate vale la mitad."""
    return sum((p > n) + (p == n) / 2 for p in positivos for n in negativos) / (len(positivos) * len(negativos))


def con_intervalo(positivos: list[float], negativos: list[float], n: int = 1000) -> dict:
    if not positivos or not negativos:
        raise ValueError("hacen falta imagenes con y sin la enfermedad")
    azar = random.Random(0)
    muestras = sorted(auroc(azar.choices(positivos, k=len(positivos)), azar.choices(negativos, k=len(negativos)))
                      for _ in range(n))
    return {"auroc": round(auroc(positivos, negativos), 3), "positivos": len(positivos), "negativos": len(negativos),
            "ic95": [round(muestras[int(n * 0.025)], 3), round(muestras[int(n * 0.975) - 1], 3)]}


def medir(resultados: list[tuple[int, list[float]]]) -> dict:
    """'resultados': grado real y parecido con cada texto, por imagen."""
    def desde(corte: int) -> dict:
        puntos = [(g, max(c[corte:]) - max(c[:corte])) for g, c in resultados]
        return con_intervalo([p for g, p in puntos if g >= corte], [p for g, p in puntos if g < corte])

    principal = desde(2)
    return {"grado_2_o_mas": principal, "cualquier_grado": desde(1),
            "descartado": principal["ic95"][0] <= MINIMO}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="flair")
    ap.add_argument("--limite", type=int, help="solo comprueba el circuito con N imagenes; no mide")
    ap.add_argument("--salida", default="/reports/evaluacion-vision.json")
    args = ap.parse_args()
    if not ZIP.is_file():
        raise SystemExit(f"Falta {ZIP}. Ver docs/adr/0009-imagenes-publicas-para-evaluar.md")

    sha = cargar_registro()[args.modelo].checkpoint.sha256
    adaptador = crear_adaptadores(get_settings().vision_url, {args.modelo: sha})[args.modelo]
    if motivo := adaptador.motivo_no_disponible():
        raise SystemExit(f"{args.modelo}: {motivo}")
    tarea = Tarea(tipo="similitud", textos=TEXTOS)
    resultados, inicio = [], time.perf_counter()
    with zipfile.ZipFile(ZIP) as z:
        lista = leer_prueba(z)
        for i, (ruta, grado) in enumerate(lista[:args.limite], 1):
            if z.getinfo(ruta).file_size > MAX_IMAGEN:
                raise SystemExit("una imagen es demasiado grande")
            # IDRiD no indica el ojo en las etiquetas; el modelo no lo usa.
            imagen = Imagen(z.read(ruta), Modalidad.FONDO_DE_OJO, "OD", TipoDato.IMAGEN_REAL)
            adaptador.validar(imagen, tarea)
            resultados.append((grado, [v.coseno for v in adaptador.ejecutar(imagen, tarea).valores]))
            if i % 10 == 0:
                print(f"  {i}/{len(lista)}  {time.perf_counter() - inicio:.0f} s", flush=True)
    if args.limite:
        print(f"Circuito comprobado con {len(resultados)} imagenes. No es una medicion.")
        return
    with ZIP.open("rb") as f:
        sha_zip = hashlib.file_digest(f, "sha256").hexdigest()
    informe = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modelo": args.modelo,
               "checkpoint_sha256": sha, "preproceso": adaptador.version_preproceso, "conjunto": "IDRiD, prueba",
               "conjunto_sha256": sha_zip, "imagenes": len(resultados), "textos": TEXTOS, **medir(resultados),
               "aviso": "FLAIR incluyo IDRiD en su entrenamiento: el resultado puede ser mejor que el real. "
                        "No es una validacion clinica."}
    Path(args.salida).write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
