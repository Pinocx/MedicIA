"""Mide los signos de alarma con consultas inventadas (MIA-27). No es una validacion clinica.

El grupo 'ajuste' muestra cada fallo para corregir las reglas. Del grupo 'reserva' solo se muestran
totales: si se corrige mirando sus fallos, deja de servir para comprobar.

Uso: python -m app.tools.evaluate_alarms
"""
import json
from pathlib import Path

from ..assistant.alarms import VERSION, detectar
from ..cases.schema import DatosClinicos

RUTA = Path("/data/eval/consultas-alarmas.json")


def medir(consultas: list[dict]) -> dict:
    """'avisa' cuenta cualquier alarma; 'exacta', solo la esperada."""
    r = {"urgencias": 0, "avisa": 0, "exacta": 0, "sin_urgencia": 0, "falsas": 0, "fallos": []}
    for c in consultas:
        ids = [a.id for a in detectar(DatosClinicos(**c["datos"]))]
        if c["esperada"]:
            r["urgencias"] += 1
            r["avisa"] += bool(ids)
            r["exacta"] += c["esperada"] in ids
        else:
            r["sin_urgencia"] += 1
            r["falsas"] += bool(ids)
        if (c["esperada"] not in ids) if c["esperada"] else ids:
            r["fallos"].append((c["id"], c["esperada"], ids))
    return r


def main() -> None:
    consultas = json.loads(RUTA.read_text(encoding="utf-8"))
    print(f"Reglas: {VERSION}")
    for grupo in ("ajuste", "reserva"):
        r = medir([c for c in consultas if c["grupo"] == grupo])
        print(f"{grupo}: avisa en {r['avisa']}/{r['urgencias']} urgencias, con la alarma esperada en {r['exacta']}; "
              f"falsas alarmas {r['falsas']}/{r['sin_urgencia']}")
        if grupo == "ajuste":
            for f in r["fallos"]:
                print("  ", *f)


if __name__ == "__main__":
    main()
