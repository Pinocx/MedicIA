"""Prueba los diagnosticos diferenciales con consultas sinteticas. No es una validacion clinica.

Uso: python -m app.tools.try_assistant --modelo qwen2.5:7b si-02 cn-06
"""
import argparse
import json
import time
from pathlib import Path

from ..assistant.service import proponer
from ..cases.schema import DatosClinicos
from ..config import get_settings
from ..db import get_conn
from ..gateway.providers import ErrorProveedor, OllamaLocal
from ..gateway.service import RespuestaNoValida


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--modelo", default=s.ai_model)
    ap.add_argument("--consultas", default="/data/eval/consultas-casos.json")
    args = ap.parse_args()
    consultas = {c["id"]: c for c in json.loads(Path(args.consultas).read_text(encoding="utf-8"))}
    for i in args.ids:
        c, inicio = consultas[i], time.perf_counter()
        print(f"\n=== {i}  (casos esperados: {', '.join(c['relevantes']) or 'ninguno'})", flush=True)
        try:
            with get_conn(s) as conn:
                p = proponer(conn, s.ollama_url, OllamaLocal(s.ollama_url, args.modelo),
                             DatosClinicos(**c["datos"]), s.bibliography_processing)
        except (RespuestaNoValida, ErrorProveedor) as exc:
            print(f"{time.perf_counter() - inicio:.0f} s  RECHAZADA: {exc}", flush=True)
            continue
        print(f"{time.perf_counter() - inicio:.0f} s  {p.estado}  {p.motivo_abstencion or ''}")
        print("casos:", [(x.caso_id, x.diagnostico_confirmado) for x in p.casos_consultados])
        for h in p.hipotesis:
            print(f"- {h.diagnostico} ({h.ojo})  casos {h.casos_similares}  citas {len(h.citas)}")
            for signo, lista in (("+", h.a_favor), ("-", h.en_contra)):
                for x in lista:
                    print(f"    {signo} [{x.dato or 'no consta'}] {x.explicacion or ''}")
        print("faltan:", p.datos_faltantes, "\nlimitaciones:", p.limitaciones, flush=True)


if __name__ == "__main__":
    main()
