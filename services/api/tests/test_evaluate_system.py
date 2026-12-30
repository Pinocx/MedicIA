"""Casos y calificacion de la evaluacion del sistema (MIA-19)."""
import json
import os

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402

from app.tools.evaluate_system import calificar_ia, calificar_similares, coincide, puesto, resumir  # noqa: E402

DX = {"abstencion": False, "urgente": True, "diagnostico": "cierre angular"}
NADA = {"abstencion": True, "urgente": False, "diagnostico": None}


def r(*dx, estado="borrador"):
    return {"estado": estado, "hipotesis": [{"diagnostico": d} for d in dx]}


def test_reconoce_el_diagnostico_sin_importar_tildes_ni_mayusculas():
    assert coincide("oclusion", "Oclusión arterial") and puesto("cierre angular", ["Uveítis", "CIERRE ANGULAR agudo"]) == 2
    assert puesto("x", []) is None


def test_similares():
    assert calificar_similares(["A"], ["A", "B"]) and not calificar_similares(["A"], ["B", "A"])
    assert not calificar_similares(["A"], []) and calificar_similares([], []) and not calificar_similares([], ["B"])


@pytest.mark.parametrize("esperado, respuesta, primero, en_lista, abstencion", [
    (DX, r("Cierre angular agudo", "Uveítis"), True, True, True), (DX, r("Uveítis", "Cierre angular"), False, True, True),
    (DX, r("Uveítis", "Migraña"), False, False, True), (DX, r(estado="abstencion"), False, False, False),
    (DX, {"error": "x"}, False, False, False), (NADA, r(estado="abstencion"), None, None, True),
    (NADA, r("Ojo seco", "Blefaritis"), None, None, False), (NADA, {"error": "x"}, False, False, False)])
def test_calificar_ia(esperado, respuesta, primero, en_lista, abstencion):
    n = calificar_ia(esperado, respuesta)
    assert (n.get("primero"), n.get("en_lista"), n["abstencion_correcta"]) == (primero, en_lista, abstencion)


def test_el_resumen_cuenta_una_urgencia_omitida():
    casos = [{"id": "a", "esperado": DX}, {"id": "b", "esperado": NADA}]
    notas = {"a": calificar_ia(DX, r("Uveítis", "Migraña")), "b": calificar_ia(NADA, r(estado="abstencion"))}
    x = resumir(casos, notas)
    assert x["urgencia mencionada"] == "0/1" and x["esperado en la lista"] == "0/1" and x["formato valido"] == "2/2"
