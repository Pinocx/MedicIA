"""Lee las hojas inventadas que carga el oftalmologo en la revision en linea y le devuelve lo que propone la IA (ADR-0011).

Corre en su propio contenedor, 'puente', el unico que ve a la vez la cola de la revision y la IA. La revision
nunca lo llama: deja el PDF en su archivo y este lo busca. Uso: python -m app.tools.responder_hojas
"""
import dataclasses
import os
import time
from pathlib import Path

import psycopg

from ..assistant.service import Propuesta, proponer
from ..cases.schema import DatosClinicos
from ..cases.sheet import Hoja, HojaNoLegible, datos_de_hoja, leer_hoja
from ..cases.similar import CasoSimilar
from ..config import Settings, get_settings
from ..db import get_conn
from ..gateway.providers import ErrorProveedor, crear_proveedor
from ..gateway.service import EnvioBloqueado, RespuestaNoValida
from ..revision.almacen import Almacen
from .review_sheet import respuesta_json

PAUSA = 5  # segundos


def _caso(c: CasoSimilar) -> dict:
    x = c.comparacion
    return {"titulo": f"{c.diagnostico_confirmado} ({c.diagnostico_ojo})", "detalle": f"{c.caso_id}, caso inventado.",
            "tablas": [[t, [[p.campo, p.consulta or "no consta", p.caso or "no consta"] for p in pares]]
                       for t, pares in (("Diferencias", x.diferencias), ("Coincidencias", x.coincidencias)) if pares]}


def armar_bloque(id: str, hoja: Hoja, datos: DatosClinicos, r: Propuesta) -> dict:
    """Primero lo leido y el diagnostico; despues, los casos comparados. La bibliografia no sale de este equipo."""
    b = respuesta_json(0, {"id": id, "datos": datos.model_dump(mode="json")}, dataclasses.asdict(r))
    si_no = [["si", "Sí"], ["no", "No"]]
    b["items"].insert(0, {"id": f"ia-{id}-lectura", "texto": "¿Los datos de arriba coinciden con su hoja?", "opciones": si_no, "comentario": True,
                          "detalle": " ".join(["No se cargó: " + "; ".join(hoja.no_cargado) + "." if hoja.no_cargado else "", *hoja.avisos]).strip()})
    b["items"].append({"id": f"ia-{id}-suyo", "texto": "¿Cuál sería su diagnóstico?", "opciones": [], "comentario": True, "grupo": "En conjunto"})
    return b | {"titulo": b["titulo"].removeprefix("Caso 0. "), "modelo": r.trazabilidad.modelo if r.trazabilidad else "ninguno",
                "avisos": [a for a in r.avisos if "bibliograf" not in a.lower()], "faltantes": r.datos_faltantes,
                "casos": [_caso(c) for c in r.casos_consultados]}


def responder(s: Settings, id: str, pdf: bytes) -> tuple[str, str, dict | None]:
    """(estado, mensaje, bloque). Los mensajes nunca llevan el contenido de la hoja."""
    try:
        hoja = leer_hoja(pdf)
        datos = datos_de_hoja(hoja)
        with get_conn(s) as conn:
            return "lista", "", armar_bloque(id, hoja, datos, proponer(conn, s.ollama_url, crear_proveedor(s), datos, s.bibliography_processing))
    except HojaNoLegible as exc:
        return "rechazada", f"{exc}.", None
    except EnvioBloqueado:
        return "rechazada", "La política de datos no permitió enviar la hoja a la IA.", None
    except RespuestaNoValida:
        return "fallo", "La IA dio una respuesta que no cumple las reglas y se descartó.", None
    except (ErrorProveedor, psycopg.Error, OSError, RuntimeError) as exc:
        print(f"{id}: {type(exc).__name__}", flush=True)
        return "fallo", "La IA no está disponible en este momento. Puede cargar la hoja de nuevo más tarde.", None


def main() -> None:
    s = get_settings()
    if s.ai_provider == "ollama" and (modelo := os.environ.get("REVISION_MODELO")):
        s = s.model_copy(update={"ai_model": modelo})
    ruta = Path(os.environ.get("REVISION_COLA", "/revision")) / "revision.sqlite3"
    while not ruta.is_file():  # lo crea la revision, para que sea suyo
        time.sleep(PAUSA)
    almacen = Almacen(ruta)
    almacen.retomar_hojas()
    print(f"Esperando hojas. Modelo: {s.ai_model}", flush=True)
    while True:
        if (tomada := almacen.tomar_hoja()) is None:
            time.sleep(PAUSA)
            continue
        inicio = time.monotonic()
        try:
            r = responder(s, *tomada)
        except Exception as exc:  # una hoja no puede detener a las demas
            print(f"{tomada[0]}: {type(exc).__name__}", flush=True)
            r = "fallo", "No se pudo procesar la hoja.", None
        almacen.terminar_hoja(tomada[0], *r)
        print(f"{tomada[0]}: {r[0]}, {time.monotonic() - inicio:.0f} s", flush=True)


if __name__ == "__main__":
    main()
