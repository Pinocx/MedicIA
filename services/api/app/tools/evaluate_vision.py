"""Mide un modelo de imagen con los conjuntos publicos del ADR-0009. No es una funcion clinica.

Unica ruta que lee imagenes de pacientes: solo esos archivos, sin descomprimirlos, sin base de datos
y con resultados agregados. El orquestador y el gateway las siguen bloqueando.

Uso: python -m app.tools.evaluate_vision [--conjunto idrid|hygd|idrid-corte] [--modelo flair] [--limite 5]
"""
import argparse
import csv
import hashlib
import io
import json
import math
import random
import time
import zipfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from ..config import get_settings
from ..gateway.policy import TipoDato
from ..vision.adapters import crear_adaptadores
from ..vision.contract import Imagen, Modalidad, Tarea
from ..vision.registry import cargar_registro

CARPETA = Path("/data/eval_images")
# Nombres de clase que publican los autores de FLAIR, del grado 0 al 4. No se ajustan (ADR-0009).
TEXTOS = ("no diabetic retinopathy", "mild diabetic retinopathy", "moderate diabetic retinopathy",
          "severe diabetic retinopathy", "proliferative diabetic retinopathy")
TEXTOS_GLAUCOMA = ("no glaucoma", "glaucoma")
MINIMO = 0.70
MAX_IMAGEN = 30_000_000


def leer_prueba(z: zipfile.ZipFile, grupo: str = "testing") -> list[tuple[str, int]]:
    """(ruta dentro del ZIP, grado) de las imagenes de prueba o, con 'training', de ajuste. Falla si falta o sobra alguna."""
    archivos = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n]
    etiquetas = [n for n in archivos if n.lower().endswith(".csv") and grupo in n.lower()]
    imagenes = {PurePosixPath(n).stem: n for n in archivos
                if n.lower().endswith(".jpg") and f"{grupo} set" in n.lower()}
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


def leer_hygd(z: zipfile.ZipFile) -> list[tuple[str, tuple[str, int]]]:
    """(ruta dentro del ZIP, (paciente, 1 si tiene glaucoma)). Falla si falta o sobra alguna imagen."""
    etiquetas = [n for n in z.namelist() if n.endswith("/Labels.csv")]
    imagenes = {PurePosixPath(n).name: n for n in z.namelist() if n.lower().endswith(".jpg")}
    if len(etiquetas) != 1 or not imagenes:
        raise ValueError("el archivo no tiene la estructura esperada de HYGD")
    casos = {f["Image Name"].strip(): (f["Patient"].strip(), {"GON+": 1, "GON-": 0}.get(f["Label"].strip()))
             for f in csv.DictReader(io.StringIO(z.read(etiquetas[0]).decode("utf-8-sig")))}
    if set(casos) != set(imagenes) or any(e is None or not p for p, e in casos.values()):
        raise ValueError("las etiquetas no coinciden con las imagenes")
    if len(set(casos.values())) != len({p for p, _ in casos.values()}):
        raise ValueError("un paciente tiene etiquetas distintas")
    return [(imagenes[n], casos[n]) for n in sorted(casos)]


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


def medir_hygd(resultados: list[tuple[tuple[str, int], list[float]]]) -> dict:
    """Una puntuacion por paciente: la media de sus imagenes, que no son independientes."""
    pacientes = defaultdict(list)
    for clave, (sin, con) in resultados:
        pacientes[clave].append(con - sin)
    medias = [(etiqueta, sum(v) / len(v)) for (_, etiqueta), v in pacientes.items()]
    r = con_intervalo([m for e, m in medias if e], [m for e, m in medias if not e])
    return {"glaucoma_por_paciente": r, "descartado": r["ic95"][0] <= MINIMO}


SENSIBILIDAD, ESPECIFICIDAD = 0.85, 0.825  # minimos para no descartar (ADR-0009)
SENSIBILIDAD_AL_ELEGIR = 0.90


def leer_ajuste_y_prueba(z: zipfile.ZipFile) -> list[tuple[str, tuple[bool, int]]]:
    """(ruta, (es de prueba, grado)): el reparto de los autores de IDRiD."""
    return [(ruta, (grupo == "testing", grado)) for grupo in ("training", "testing")
            for ruta, grado in leer_prueba(z, grupo)]


def proporcion(si: int, total: int) -> dict:
    """Con el intervalo de Wilson del 95 %."""
    z, p = 1.96, si / total
    centro, ancho = p + z * z / (2 * total), z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return {"valor": round(p, 3), "aciertos": si, "total": total,
            "ic95": [round((centro + s * ancho) / (1 + z * z / total), 3) for s in (-1, 1)]}


def elegir_corte(enfermos: list[float]) -> float:
    """El corte mas alto que senala al menos al 90 % de los enfermos. Se senala si puntua el corte o mas."""
    return sorted(enfermos, reverse=True)[math.ceil(SENSIBILIDAD_AL_ELEGIR * len(enfermos)) - 1]


def medir_corte(resultados: list[tuple[tuple[bool, int], list[float]]]) -> dict:
    """El corte se elige con las imagenes de ajuste y se mide solo en las de prueba, que no intervienen en elegirlo."""
    puntos = [(prueba, g, max(c[2:]) - max(c[:2])) for (prueba, g), c in resultados]
    corte = elegir_corte([p for prueba, g, p in puntos if not prueba and g >= 2])
    prueba = [(g, p >= corte) for es_prueba, g, p in puntos if es_prueba]
    sens = proporcion(sum(s for g, s in prueba if g >= 2), sum(g >= 2 for g, _ in prueba))
    esp = proporcion(sum(not s for g, s in prueba if g < 2), sum(g < 2 for g, _ in prueba))
    return {"corte": corte, "sensibilidad": sens, "especificidad": esp,
            "sin_senalar_por_grado": {str(k): f"{sum(not s for g, s in prueba if g == k)} de {sum(g == k for g, _ in prueba)}"
                                      for k in range(5)},
            "descartado": sens["valor"] < SENSIBILIDAD or esp["valor"] < ESPECIFICIDAD}


@dataclass(frozen=True)
class Conjunto:
    nombre: str
    archivo: str
    textos: tuple[str, ...]
    leer: Callable
    medir: Callable
    salida: str
    aviso: str


CONJUNTOS = {
    "idrid": Conjunto("IDRiD, prueba", "B. Disease Grading.zip", TEXTOS, leer_prueba, medir, "evaluacion-vision.json",
                      "FLAIR incluyo IDRiD en su entrenamiento: el resultado puede ser mejor que el real. "
                      "No es una validacion clinica."),
    "idrid-corte": Conjunto("IDRiD, corte elegido en ajuste y medido en prueba", "B. Disease Grading.zip", TEXTOS,
                            leer_ajuste_y_prueba, medir_corte, "evaluacion-vision-corte.json",
                            "FLAIR incluyo IDRiD en su entrenamiento: el resultado puede ser mejor que el real. "
                            "El corte no se usa en el producto. No es una validacion clinica."),
    "hygd": Conjunto("HYGD 1.1.0", "hygd-1.1.0.zip", TEXTOS_GLAUCOMA, leer_hygd, medir_hygd,
                     "evaluacion-vision-glaucoma.json",
                     "Un solo hospital, con mas enfermos que una consulta habitual. No es una validacion clinica.")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conjunto", choices=CONJUNTOS, default="idrid")
    ap.add_argument("--modelo", default="flair")
    ap.add_argument("--limite", type=int, help="solo comprueba el circuito con N imagenes; no mide")
    ap.add_argument("--salida")
    args = ap.parse_args()
    conjunto = CONJUNTOS[args.conjunto]
    archivo = CARPETA / conjunto.archivo
    if not archivo.is_file():
        raise SystemExit(f"Falta {archivo}. Ver docs/adr/0009-imagenes-publicas-para-evaluar.md")

    sha = cargar_registro()[args.modelo].checkpoint.sha256
    adaptador = crear_adaptadores(get_settings().vision_url, {args.modelo: sha})[args.modelo]
    if motivo := adaptador.motivo_no_disponible():
        raise SystemExit(f"{args.modelo}: {motivo}")
    tarea = Tarea(tipo="similitud", textos=conjunto.textos)
    resultados, inicio = [], time.perf_counter()
    with zipfile.ZipFile(archivo) as z:
        lista = conjunto.leer(z)
        for i, (ruta, etiqueta) in enumerate(lista[:args.limite], 1):
            if z.getinfo(ruta).file_size > MAX_IMAGEN:
                raise SystemExit("una imagen es demasiado grande")
            # Las etiquetas no indican el ojo; el modelo no lo usa.
            imagen = Imagen(z.read(ruta), Modalidad.FONDO_DE_OJO, "OD", TipoDato.IMAGEN_REAL)
            adaptador.validar(imagen, tarea)
            resultados.append((etiqueta, [v.coseno for v in adaptador.ejecutar(imagen, tarea).valores]))
            if i % 50 == 0:
                print(f"  {i}/{len(lista)}  {time.perf_counter() - inicio:.0f} s", flush=True)
    if args.limite:
        print(f"Circuito comprobado con {len(resultados)} imagenes. No es una medicion.")
        return
    with archivo.open("rb") as f:
        sha_zip = hashlib.file_digest(f, "sha256").hexdigest()
    informe = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modelo": args.modelo,
               "checkpoint_sha256": sha, "preproceso": adaptador.version_preproceso, "conjunto": conjunto.nombre,
               "conjunto_sha256": sha_zip, "imagenes": len(resultados), "textos": conjunto.textos,
               **conjunto.medir(resultados), "aviso": conjunto.aviso}
    Path(args.salida or f"/reports/{conjunto.salida}").write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
