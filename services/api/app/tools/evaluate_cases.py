"""Mide la busqueda de casos similares con consultas sinteticas (MIA-11).

'ajuste' se uso para elegir los pesos; 'control' se escribio despues de fijarlos.

Uso: python -m app.tools.evaluate_cases
"""
import argparse
import json
from pathlib import Path

from ..cases.compare import texto_clinico
from ..cases.schema import DatosClinicos
from ..cases.similar import buscar_similares
from ..config import get_settings
from ..db import get_conn
from ..embeddings import comprobar_modelo, embed_fragmentos


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--consultas", default="/data/eval/consultas-casos.json")
    args = ap.parse_args()
    s = get_settings()
    digest = comprobar_modelo(s.ollama_url)
    consultas = json.loads(Path(args.consultas).read_text(encoding="utf-8"))
    with get_conn(s) as conn:
        for grupo in sorted({q["grupo"] for q in consultas}):
            en_primero = en_lista = con = avisados = sin = 0
            print(f"\n{grupo}")
            for q in (q for q in consultas if q["grupo"] == grupo):
                d = DatosClinicos(**q["datos"])
                r = buscar_similares(conn, d, embed_fragmentos(s.ollama_url, [texto_clinico(d)])[0], digest)
                ids = [c.caso_id for c in r.casos]
                if q["relevantes"]:
                    con += 1
                    en_primero += ids[:1] != [] and ids[0] in q["relevantes"]
                    en_lista += bool(set(ids) & set(q["relevantes"]))
                else:
                    sin += 1
                    avisados += not ids
                print(f"  {q['id']}  esperado {q['relevantes'] or 'ninguno'}  obtenido {ids or 'ninguno'}")
            print(f"  caso esperado en primer lugar {en_primero}/{con}, entre los 3 primeros {en_lista}/{con}; "
                  f"sin similares, bien avisado {avisados}/{sin}")


if __name__ == "__main__":
    main()
