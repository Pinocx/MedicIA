"""Compara modelos locales de embeddings con preguntas de respuesta conocida (D-01).

Usa los fragmentos de los reportes limpios y, solo en memoria, los libros que se
indiquen con --libro. No modifica la base. Las preguntas estan en data/eval/.

Un fragmento es correcto si pertenece a la fuente esperada y contiene la expresion
de 'respuesta'. No cuentan los de las listas de referencias.

Uso (dentro del contenedor, con Ollama en el equipo):
    python -m app.tools.compare_embeddings --libro "Bradford" --out /reports/embeddings.json
"""
import argparse
import json
import math
import random
import re
import statistics
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from ..config import get_settings
from ..db import get_conn
from ..ingest.chunk import clave, fragmentar, leer_marcadores, secciones
from ..storage import get_client

TAREA = "Given a clinical question, retrieve ophthalmology passages that answer it"
# Formato que pide cada modelo para preguntas y documentos.
MODELOS = {
    "bge-m3": ("{}", "{}"),
    "qwen3-embedding:0.6b": (f"Instruct: {TAREA}\nQuery:{{}}", "{}"),
    "nomic-embed-text-v2-moe": ("search_query: {}", "search_document: {}"),
}
LOCALES = {"localhost", "127.0.0.1", "host.docker.internal"}
LOTE = 16


def comprobar_local(url: str, modelos: list[str]) -> None:
    """La bibliografia no puede salir del equipo (ADR-0002)."""
    if urllib.parse.urlsplit(url).hostname not in LOCALES:
        raise SystemExit("La URL de Ollama debe ser local")
    if any("cloud" in m for m in modelos):
        raise SystemExit("Los modelos en la nube de Ollama no estan permitidos")


def embed(url: str, modelo: str, textos: list[str]) -> list[list[float]]:
    # truncate=False: un fragmento que no cabe debe dar error, no recortarse en silencio.
    cuerpo = json.dumps({"model": modelo, "input": textos, "truncate": False, "keep_alive": "2m"}).encode()
    req = urllib.request.Request(f"{url}/api/embed", cuerpo, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        vectores = json.load(r)["embeddings"]
    if len(vectores) != len(textos):
        raise RuntimeError("respuesta incompleta de Ollama")
    return [normalizar(v) for v in vectores]


def normalizar(v: list[float]) -> list[float]:
    norma = math.sqrt(sum(x * x for x in v))
    if not norma:
        raise ValueError("vector nulo")
    return [x / norma for x in v]


def es_correcto(pregunta: dict, fragmento: dict) -> bool:
    return (any(f in fragmento["fuente"] for f in pregunta["fuentes"])
            and clave(fragmento["seccion"]).lstrip("0123456789") not in {"references", "referencias", "bibliografia"}
            and re.search(pregunta["respuesta"], fragmento["texto"], re.I) is not None)


def posicion(consulta: list[float], vectores: list[list[float]], correctos: set[int]) -> int:
    """Posicion, desde 1, del primer fragmento correcto."""
    puntos = [sum(a * b for a, b in zip(consulta, v)) for v in vectores]
    mejor = max(puntos[i] for i in correctos)
    # Los empates con fragmentos incorrectos cuentan en contra.
    return 1 + sum(p >= mejor for i, p in enumerate(puntos) if i not in correctos)


def resumen(posiciones: list[int]) -> dict[str, float]:
    n = len(posiciones)
    return {"n": n, "acierto@1": sum(p == 1 for p in posiciones) / n,
            "acierto@5": sum(p <= 5 for p in posiciones) / n,
            "acierto@10": sum(p <= 10 for p in posiciones) / n,
            "mrr@10": sum(1 / p for p in posiciones if p <= 10) / n}


def diferencia(a: list[int], b: list[int], repeticiones: int = 5000) -> tuple[float, float, float]:
    """Diferencia de MRR@10 (a - b) e intervalo del 95 % por remuestreo de preguntas."""
    d = [(1 / x if x <= 10 else 0) - (1 / y if y <= 10 else 0) for x, y in zip(a, b)]
    rnd = random.Random(0)
    medias = sorted(statistics.fmean(rnd.choices(d, k=len(d))) for _ in range(repeticiones))
    return statistics.fmean(d), medias[int(0.025 * repeticiones)], medias[int(0.975 * repeticiones)]


def cargar_fragmentos(libros: list[str]) -> list[dict]:
    s = get_settings()
    with get_conn(s) as conn:
        filas = conn.execute(
            "SELECT d.source_path, s.title, c.text FROM ingest.chunks c "
            "JOIN ingest.sections s ON s.id = c.section_id JOIN ingest.documents d ON d.id = c.document_id "
            "WHERE d.pii_status = 'clean' AND d.doc_profile = 'case_report' ORDER BY 1, c.ordinal").fetchall()
        salida = [{"fuente": f, "seccion": t, "texto": x} for f, t, x in filas]
        for libro in libros:
            doc = conn.execute("SELECT id, source_path, original_object_key FROM ingest.documents "
                               "WHERE starts_with(source_path, %s)", (libro,)).fetchall()
            if len(doc) != 1:
                raise SystemExit(f"'{libro}' debe coincidir con un solo documento")
            doc_id, ruta, key = doc[0]
            paginas = conn.execute("SELECT page_number, text FROM ingest.pages WHERE document_id = %s ORDER BY 1",
                                   (doc_id,)).fetchall()
            lineas = [(n, x) for n, t in paginas for x in t.split("\n") if x.strip()]
            with tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp) / "doc.pdf"
                get_client(s, fast=False).fget_object(s.minio_bucket_originals, key, str(local))
                secs = secciones(lineas, leer_marcadores(local), ruta)
            salida += [{"fuente": ruta, "seccion": secs[f.seccion].titulo, "texto": f.texto}
                       for f in fragmentar(lineas, secs)]
    return salida


def evaluar(url: str, modelo: str, preguntas: list[dict], fragmentos: list[dict]) -> dict:
    f_consulta, f_documento = MODELOS[modelo]
    embed(url, modelo, ["calentamiento"])  # la carga del modelo no cuenta en los tiempos
    inicio = time.perf_counter()
    vectores: list[list[float]] = []
    for i in range(0, len(fragmentos), LOTE):
        vectores += embed(url, modelo, [f_documento.format(f["texto"]) for f in fragmentos[i:i + LOTE]])
    t_docs = time.perf_counter() - inicio
    posiciones, tiempos = [], []
    for p in preguntas:
        inicio = time.perf_counter()
        consulta = embed(url, modelo, [f_consulta.format(p["pregunta"])])[0]
        tiempos.append(time.perf_counter() - inicio)
        posiciones.append(posicion(consulta, vectores, {i for i, f in enumerate(fragmentos) if es_correcto(p, f)}))
    por_idioma = {k: resumen([x for x, p in zip(posiciones, preguntas) if p["idioma_fuente"] == k])
                  for k in sorted({p["idioma_fuente"] for p in preguntas})}
    return {"modelo": modelo, "dimension": len(vectores[0]), "segundos_por_100_fragmentos": 100 * t_docs / len(fragmentos),
            "ms_por_pregunta": 1000 * statistics.median(tiempos), "total": resumen(posiciones), **por_idioma,
            "posiciones": dict(zip((p["id"] for p in preguntas), posiciones))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preguntas", default="/data/eval/preguntas-embeddings.json")
    ap.add_argument("--libro", action="append", default=[])
    ap.add_argument("--modelo", action="append", choices=MODELOS)
    ap.add_argument("--url", default="http://host.docker.internal:11434")
    ap.add_argument("--out", default="")
    ap.add_argument("--solo-comprobar", action="store_true", help="valida las preguntas sin usar modelos")
    args = ap.parse_args()

    modelos = args.modelo or list(MODELOS)
    comprobar_local(args.url, modelos)
    preguntas = json.loads(Path(args.preguntas).read_text(encoding="utf-8"))
    fragmentos = cargar_fragmentos(args.libro)
    print(f"{len(preguntas)} preguntas, {len(fragmentos)} fragmentos")
    cuenta = {p["id"]: sum(es_correcto(p, f) for f in fragmentos) for p in preguntas}
    if sin := [k for k, v in cuenta.items() if not v]:
        raise SystemExit(f"Preguntas sin ningun fragmento correcto: {', '.join(sin)}")
    if args.solo_comprobar:
        print("Fragmentos correctos por pregunta:", cuenta)
        return

    resultados = []
    for m in modelos:
        r = evaluar(args.url, m, preguntas, fragmentos)
        resultados.append(r)
        print(f"\n{m}  dim {r['dimension']}  {r['segundos_por_100_fragmentos']:.1f} s/100 fragmentos  "
              f"{r['ms_por_pregunta']:.0f} ms/pregunta")
        for grupo in ("total", *sorted({p["idioma_fuente"] for p in preguntas})):
            print(f"  {grupo:<6}" + "  ".join(f"{k} {v:.2f}" for k, v in r[grupo].items()), flush=True)
    for i, a in enumerate(resultados):
        for b in resultados[i + 1:]:
            d, lo, hi = diferencia(list(a["posiciones"].values()), list(b["posiciones"].values()))
            print(f"\nMRR {a['modelo']} - {b['modelo']}: {d:+.3f} [{lo:+.3f}, {hi:+.3f}]")
    if args.out:
        Path(args.out).write_text(json.dumps(resultados, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
