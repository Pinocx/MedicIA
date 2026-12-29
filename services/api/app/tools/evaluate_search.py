"""Mide la busqueda en bibliografia tal como esta en la base (MIA-07).

Omite las preguntas cuyas fuentes no estan indexadas.

Uso: python -m app.tools.evaluate_search
"""
import argparse
import json
from pathlib import Path

from ..config import get_settings
from ..db import get_conn
from ..embeddings import comprobar_modelo, embed_consulta
from ..search.bibliography import COBERTURA, VISIBLES, fusionar, por_palabras, por_significado
from .compare_embeddings import diferencia, es_correcto, resumen

SIN_ACIERTO = 10**6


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
        fragmentos = [(i, {"fuente": f, "seccion": t, "texto": x}) for i, f, t, x in
                      conn.execute(f"SELECT c.id, d.source_path, s.title, c.text FROM {VISIBLES}")]
        for archivo in archivos:
            preguntas = json.loads(Path(archivo).read_text(encoding="utf-8"))
            pos: dict[str, list[int]] = {"significado": [], "palabras": [], "hibrida": []}
            omitidas, detalle = 0, []
            for p in preguntas:
                correctos = {i for i, f in fragmentos if es_correcto(p, f)}
                if not correctos:
                    omitidas += 1
                    continue
                sig = por_significado(conn, embed_consulta(s.ollama_url, p["pregunta"]), digest)
                pal = por_palabras(conn, p["pregunta"])
                for modo, ids in (("significado", sig), ("palabras", pal), ("hibrida", fusionar(sig, por_palabras(conn, p["pregunta"], COBERTURA)))):
                    pos[modo].append(primera(ids, correctos))
                detalle.append((p["id"], *(v[-1] if v[-1] < SIN_ACIERTO else "-" for v in pos.values())))
            print(f"\n{Path(archivo).name}: {len(detalle)} preguntas, {omitidas} omitidas (fuente sin indexar)")
            if not detalle:
                continue
            for modo, v in pos.items():
                print(f"  {modo:<12}" + "  ".join(f"{k} {x:.2f}" for k, x in resumen(v).items()))
            d, lo, hi = diferencia(pos["hibrida"], pos["significado"])
            print(f"  MRR hibrida - significado: {d:+.3f} [{lo:+.3f}, {hi:+.3f}]")
            print("  posiciones (significado, palabras, hibrida):", *(f"{i}:{a}/{b}/{c}" for i, a, b, c in detalle))


if __name__ == "__main__":
    main()
