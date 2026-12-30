"""Mide la busqueda en bibliografia tal como esta en la base (MIA-07).

Compara la busqueda vigente, con libros y reportes por separado, con una sola lista mezclada. Un acierto
"exacto" exige la fuente prevista; "cualquiera" acepta la respuesta en otra fuente: es mas justo con
varios libros, pero mas generoso, porque basta con que el fragmento contenga las palabras esperadas.
Omite las preguntas cuyas fuentes no estan indexadas.

Uso: python -m app.tools.evaluate_search
"""
import argparse
import json
import re
from pathlib import Path

from ..config import get_settings
from ..db import get_conn
from ..embeddings import comprobar_modelo, embed_consulta
from ..search.bibliography import COBERTURA, REPORTE, VISIBLES, fusionar, por_palabras, por_significado, repartir
from .compare_embeddings import es_correcto, resumen

SIN_ACIERTO = 10**6
LIMITES = (5, 10)


def primera(ids: list, correctos: set) -> int:
    return next((i for i, x in enumerate(ids, 1) if x in correctos), SIN_ACIERTO)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preguntas", action="append")
    args = ap.parse_args()
    archivos = args.preguntas or ["/data/eval/preguntas-embeddings.json", "/data/eval/preguntas-terminos.json"]
    s = get_settings()
    digest = comprobar_modelo(s.ollama_url)
    with get_conn(s) as conn:
        fragmentos = [(i, tipo, {"fuente": f, "seccion": t, "texto": x}) for i, tipo, f, t, x in conn.execute(
            f"SELECT c.id, d.doc_profile, d.source_path, s.title, c.text FROM {VISIBLES}")]
        tipos = {i: tipo for i, tipo, _ in fragmentos}
        for archivo in archivos:
            pos: dict[tuple, list[int]] = {}
            omitidas = 0
            for p in json.loads(Path(archivo).read_text(encoding="utf-8")):
                exactos = {i for i, _, f in fragmentos if es_correcto(p, f)}
                if not exactos:
                    omitidas += 1
                    continue
                correctos = {"exacta": exactos,
                             "cualquiera": {i for i, _, f in fragmentos if re.search(p["respuesta"], f["texto"], re.I)}}
                grupo = "reportes" if tipos[next(iter(exactos))] == REPORTE else "libros"
                vector = embed_consulta(s.ollama_url, p["pregunta"])
                mezcla, libros, reportes = (
                    fusionar(por_significado(conn, vector, digest, g), por_palabras(conn, p["pregunta"], COBERTURA, g))
                    for g in (None, False, True))
                for n in LIMITES:
                    for modo, ids in (("mezclada", mezcla[:n]), ("vigente", repartir(libros, reportes, n))):
                        for fuente, ok in correctos.items():
                            pos.setdefault((grupo, n, modo, fuente), []).append(primera(ids, ok))
            print(f"\n{Path(archivo).name}: {omitidas} preguntas omitidas (fuente sin indexar)")
            for (grupo, n, modo, fuente), v in sorted(pos.items()):
                print(f"  {grupo:<9} {len(v):>3} preguntas  {modo:<9} fuente {fuente:<11} "
                      f"acierto@{n} {resumen(v)[f'acierto@{n}']:.2f}")


if __name__ == "__main__":
    main()
