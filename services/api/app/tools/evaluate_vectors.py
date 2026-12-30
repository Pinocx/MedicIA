"""Mide si el vector de un modelo de imagen separa ojos con y sin una enfermedad (ADR-0009).

HYGD: glaucoma, por paciente. IDRiD: retinopatia diabetica de grado 2 o mas, por imagen.
OCTDL: OCT con cualquier enfermedad frente a normal, por paciente.

Entrena un clasificador lineal descartable: vive en memoria y se pierde al terminar. Cada caso se
puntua con un clasificador que no lo vio. Sin base de datos y con resultados agregados.
No es una funcion clinica.

Mide siempre un control: lo que se consigue sin ver detalles de la foto. Si el control tambien separa a los
enfermos, un buen resultado del modelo no prueba que reconozca la enfermedad.

Uso: python -m app.tools.evaluate_vectors [--conjunto hygd|idrid|octdl] [--solo-control]
       [--modelos visionfm-fundus,flair] [--limite 5]
"""
import argparse
import hashlib
import io
import json
import math
import random
import re
import time
import zipfile
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from ..config import get_settings
from ..gateway.policy import TipoDato
from ..vision.adapters import crear_adaptadores
from ..vision.contract import Imagen, Modalidad, Tarea
from ..vision.registry import cargar_registro
from .evaluate_vision import CARPETA, CONJUNTOS, MAX_IMAGEN, MINIMO, Conjunto, auroc, con_intervalo, leer_prueba, medir_hygd

PARTES = 5
CLASES_OCTDL = {"AMD", "DME", "ERM", "NO", "RAO", "RVO", "VID"}
Caso = tuple[str, int]  # paciente (en IDRiD, imagen) y 1 si tiene la enfermedad


def repartir_pacientes(casos: list[Caso], partes: int = PARTES) -> dict[str, int]:
    """Parte de cada paciente, con la misma proporcion de enfermos en todas. Siempre el mismo reparto."""
    azar, parte = random.Random(0), {}
    for etiqueta in (0, 1):
        pacientes = sorted({p for p, e in casos if e == etiqueta})
        azar.shuffle(pacientes)
        parte |= {p: i % partes for i, p in enumerate(pacientes)}
    return parte


def leer_idrid(z: zipfile.ZipFile) -> tuple[list[tuple[str, Caso]], dict[str, int]]:
    """Las 413 imagenes de ajuste, en la parte 1, y las 103 de prueba, en la 0: el reparto de sus autores."""
    lista, parte = [], {}
    for k, grupo in enumerate(("testing", "training")):
        for ruta, grado in leer_prueba(z, grupo):
            lista.append((ruta, (ruta, int(grado >= 2))))
            parte[ruta] = k
    return lista, parte


def leer_octdl(z: zipfile.ZipFile) -> list[tuple[str, Caso]]:
    """(ruta, (paciente, 1 si no es normal)), segun el nombre .../[clase]/[clase]_[paciente]_[n].jpg."""
    lista = []
    for ruta in sorted(n for n in z.namelist() if n.lower().endswith(".jpg") and "__MACOSX" not in n):
        m = re.search(r"(?:^|/)([A-Z]+)/([A-Za-z]+)_(\d+)_\d+\.jpg$", ruta, re.I)
        if not m or m[1].upper() not in CLASES_OCTDL or m[1].upper() != m[2].upper():
            raise ValueError("el archivo no tiene la estructura esperada de OCTDL")
        lista.append((ruta, (m[3], int(m[1].upper() != "NO"))))
    if not lista:
        raise ValueError("el archivo no tiene la estructura esperada de OCTDL")
    return lista


def _resolver(a: list[list[float]], b: list[float]) -> list[float]:
    """Cholesky: 'a' es simetrica y definida positiva."""
    n, m = len(b), []
    for i in range(n):
        fila: list[float] = []
        for j in range(i):
            fila.append((a[i][j] - math.sumprod(fila, m[j][:j])) / m[j][j])
        fila.append(math.sqrt(a[i][i] - math.sumprod(fila, fila)))
        m.append(fila)
    y: list[float] = []
    for i in range(n):
        y.append((b[i] - math.sumprod(m[i][:i], y)) / m[i][i])
    columnas = [[m[j][i] for j in range(i, n)] for i in range(n)]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - math.sumprod(columnas[i][1:], x[i + 1:])) / columnas[i][0]
    return x


def puntuar(vectores: list[list[float]], casos: list[Caso], parte: dict[str, int] | None = None,
            evaluar: Sequence[int] = range(PARTES)) -> list[float]:
    """Puntuacion de cada imagen con un clasificador lineal (ridge) entrenado sin su paciente.

    'evaluar': partes que se puntuan; las imagenes de las demas solo entrenan y quedan en 0.
    Sin nada que ajustar: vectores de largo 1 y una regularizacion igual a la varianza media.
    """
    unitarios = []
    for v in vectores:
        largo = math.hypot(*v)
        unitarios.append([x / largo for x in v])
    n = len(unitarios)
    g = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            g[i][j] = g[j][i] = math.sumprod(unitarios[i], unitarios[j])
    parte = parte or repartir_pacientes(casos)
    puntos = [0.0] * n
    for k in evaluar:
        dentro = [i for i in range(n) if parte[casos[i][0]] != k]
        m = len(dentro)
        medias = [sum(g[i][j] for j in dentro) / m for i in range(n)]  # de cada imagen con las de entrenamiento
        total = sum(medias[i] for i in dentro) / m
        nucleo = [[g[i][j] - medias[i] - medias[j] + total for j in dentro] for i in dentro]
        base = sum(casos[i][1] for i in dentro) / m
        regla = sum(nucleo[i][i] for i in range(m)) / m
        if regla < 1e-12:  # todos los vectores son iguales: no hay nada que aprender
            puntos = [base if parte[c[0]] == k else p for c, p in zip(casos, puntos)]
            continue
        for i in range(m):
            nucleo[i][i] += regla
        pesos = _resolver(nucleo, [casos[i][1] - base for i in dentro])
        for i in range(n):
            if parte[casos[i][0]] == k:
                puntos[i] = base + math.sumprod([g[i][j] - medias[i] - medias[j] + total for j in dentro], pesos)
    return puntos


def miniatura(contenido: bytes) -> tuple[list[float], tuple[int, int]]:
    """La foto reducida a 8 x 8 colores, y sus medidas originales."""
    img = Image.open(io.BytesIO(contenido), formats=("PNG", "JPEG"))
    medidas = img.size
    img.draft("RGB", (256, 256))
    colores = img.convert("RGB").resize((8, 8), Image.Resampling.BOX).tobytes()
    return [x / 255 for x in colores] + [1.0], medidas


def por_paciente(casos: list[Caso], puntos: list[float]) -> dict[Caso, float]:
    grupos: dict[Caso, list[float]] = {}
    for c, p in zip(casos, puntos, strict=True):
        grupos.setdefault(c, []).append(p)
    return {c: sum(v) / len(v) for c, v in grupos.items()}


def resumir(pacientes: dict[Caso, float]) -> dict:
    r = con_intervalo([v for (_, e), v in pacientes.items() if e], [v for (_, e), v in pacientes.items() if not e])
    return r | {"descartado": r["ic95"][0] <= MINIMO}


def diferencia(a: dict[Caso, float], b: dict[Caso, float], n: int = 1000) -> dict:
    """AUROC de 'a' menos el de 'b', con los mismos pacientes en cada remuestreo."""
    azar = random.Random(0)
    con, sin = ([c for c in a if c[1] == e] for e in (1, 0))

    def resta(x: list[Caso], y: list[Caso]) -> float:
        return auroc([a[c] for c in x], [a[c] for c in y]) - auroc([b[c] for c in x], [b[c] for c in y])

    m = sorted(resta(azar.choices(con, k=len(con)), azar.choices(sin, k=len(sin))) for _ in range(n))
    return {"diferencia": round(resta(con, sin), 3), "ic95": [round(m[int(n * 0.025)], 3), round(m[int(n * 0.975) - 1], 3)]}


OCTDL = Conjunto("OCTDL 4", "OCTDL.zip", (), leer_octdl, medir_hygd, "",
                 "Un solo equipo de OCT y mas enfermos que una consulta habitual. No es una validacion clinica.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", help="por defecto, los que admiten ese tipo de imagen; se compara el primero con cada uno de los demas")
    ap.add_argument("--solo-control", action="store_true", help="mide el control sin usar ningun modelo")
    ap.add_argument("--limite", type=int, help="solo comprueba el circuito con N imagenes; no mide")
    ap.add_argument("--conjunto", choices=("hygd", "idrid", "octdl"), default="hygd")
    ap.add_argument("--salida")
    args = ap.parse_args()
    es_oct = args.conjunto == "octdl"
    conjunto = OCTDL if es_oct else CONJUNTOS[args.conjunto]
    archivo = CARPETA / conjunto.archivo
    if not archivo.is_file():
        raise SystemExit(f"Falta {archivo}. Ver docs/adr/0009-imagenes-publicas-para-evaluar.md")
    modelos = [] if args.solo_control else (args.modelos or ("visionfm-oct" if es_oct else "visionfm-fundus,flair")).split(",")
    registro = cargar_registro()
    sumas = {m: registro[m].checkpoint.sha256 for m in modelos}
    adaptadores = crear_adaptadores(get_settings().vision_url, sumas)
    for m in modelos:
        if motivo := adaptadores[m].motivo_no_disponible():
            raise SystemExit(f"{m}: {motivo}")
    tarea, resultados = Tarea(tipo="caracteristicas"), {}
    with zipfile.ZipFile(archivo) as z:
        if args.conjunto == "idrid":
            lista, parte = leer_idrid(z)
            evaluar: Sequence[int] = (0,)
        else:
            lista = conjunto.leer(z)
            parte, evaluar = repartir_pacientes([c for _, c in lista]), range(PARTES)
        lista = lista[:args.limite]

        def medir(puntos: Sequence[float]) -> dict[Caso, float]:
            medidos = [i for i, c in enumerate(casos) if parte[c[0]] in evaluar]
            return por_paciente([casos[i] for i in medidos], [puntos[i] for i in medidos])

        if any(z.getinfo(r).file_size > MAX_IMAGEN for r, _ in lista):
            raise SystemExit("una imagen es demasiado grande")
        if not args.limite:
            casos = [c for _, c in lista]
            colores, medidas = zip(*(miniatura(z.read(r)) for r, _ in lista))
            por_miniatura = medir(puntuar(list(colores), casos, parte, evaluar))
            control = {"miniatura_8x8": resumir(por_miniatura),
                       "ancho_de_la_foto": resumir(medir([float(a) for a, _ in medidas])),
                       "medidas_de_la_foto": resumir(medir(puntuar([[a / 1000, b / 1000, 1.0] for a, b in medidas],
                                                                   casos, parte, evaluar)))}
            print(f"Control, sin ver detalles: {json.dumps(control)}", flush=True)
            if args.solo_control:
                return
        for m in modelos:
            vectores, inicio = [], time.perf_counter()
            for i, (ruta, _) in enumerate(lista, 1):
                imagen = Imagen(z.read(ruta), Modalidad.OCT if es_oct else Modalidad.FONDO_DE_OJO, "OD", TipoDato.IMAGEN_REAL)
                adaptadores[m].validar(imagen, tarea)
                vectores.append(list(adaptadores[m].ejecutar(imagen, tarea).valores))
                if i % 100 == 0:
                    print(f"  {m} {i}/{len(lista)}  {time.perf_counter() - inicio:.0f} s", flush=True)
            if not args.limite:
                resultados[m] = medir(puntuar(vectores, casos, parte, evaluar))
    if args.limite:
        print(f"Circuito comprobado con {len(lista)} imagenes. No es una medicion.")
        return
    with archivo.open("rb") as f:
        sha_zip = hashlib.file_digest(f, "sha256").hexdigest()
    informe = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "conjunto": conjunto.nombre,
               "conjunto_sha256": sha_zip, "imagenes": len(lista), "partes": len(set(parte.values())), "checkpoints": sumas,
               "control": control,
               "resultados": {m: resumir(r) for m, r in resultados.items()},
               "diferencias": {f"{modelos[0]} - {m}": diferencia(resultados[modelos[0]], resultados[m])
                               for m in modelos[1:]}
               | {f"{m} - miniatura": diferencia(r, por_miniatura) for m, r in resultados.items()},
               "aviso": conjunto.aviso}
    texto = json.dumps(informe, ensure_ascii=False, indent=2)
    Path(args.salida or f"/reports/evaluacion-vectores-{args.conjunto}.json").write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
