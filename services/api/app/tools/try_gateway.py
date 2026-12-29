"""Comprueba el gateway con un modelo real y un caso sintetico. No es una funcion clinica.

Uso: python -m app.tools.try_gateway [--modelo qwen2.5:7b]
"""
import argparse
import json
import time
from pathlib import Path

from pydantic import BaseModel, Field

from ..cases.compare import texto_clinico
from ..cases.schema import CasoConfirmado
from ..config import get_settings
from ..db import get_conn
from ..gateway.policy import TipoDato
from ..gateway.providers import OllamaLocal
from ..gateway.service import Parte, Tarea, ejecutar


class Resumen(BaseModel):
    ojo_mas_afectado: str = Field(max_length=20)
    hallazgos: list[str] = Field(min_length=1, max_length=5)


TAREA = Tarea("prueba_gateway", "1", "Enumera en espanol los hallazgos que constan en el caso, sin diagnosticar "
              "ni anadir nada. Responde solo con el JSON pedido.", Resumen)


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=s.ai_model)
    ap.add_argument("--caso", default="/data/synthetic/casos/CASO-SYN-0003.json")
    args = ap.parse_args()
    caso = CasoConfirmado.model_validate_json(Path(args.caso).read_bytes())
    inicio = time.perf_counter()
    with get_conn(s) as conn:
        r = ejecutar(conn, OllamaLocal(s.ollama_url, args.modelo), TAREA,
                     [Parte(TipoDato.CASO_SINTETICO, caso.id, texto_clinico(caso))], s.bibliography_processing)
    print(f"{r.modelo} ({r.version_modelo[:12]})  {time.perf_counter() - inicio:.0f} s  registro {r.run_id}")
    print(json.dumps(r.contenido.model_dump(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
