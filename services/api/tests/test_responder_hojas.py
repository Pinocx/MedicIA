"""Hojas inventadas que carga el oftalmologo: de PDF a la propuesta de la IA, sin bibliografia."""
import json
import os
from pathlib import Path

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402

import app.revision as revision  # noqa: E402
from app.assistant.service import Evidencia, Hipotesis, Propuesta  # noqa: E402
from app.cases.compare import Comparacion, Par  # noqa: E402
from app.cases.sheet import datos_de_hoja, leer_hoja  # noqa: E402
from app.cases.similar import CasoSimilar  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.gateway.providers import ErrorProveedor  # noqa: E402
from app.tools import responder_hojas as modulo  # noqa: E402
from app.tools.make_sheet import crear_pdf, lineas_de  # noqa: E402

EJEMPLO = (Path(revision.__file__).parent / "static" / "hoja-de-ejemplo.pdf").read_bytes()
PROPUESTA = Propuesta(
    "borrador", hipotesis=[Hipotesis("Queratitis", "OD", [Evidencia("Síntoma: dolor", None)], [Evidencia(None, "Hipopion")], ["CASO-SYN-0001"], [])],
    casos_consultados=[CasoSimilar("CASO-SYN-0001", "Uveítis", "OD", "Ficticia", Comparacion(diferencias=[Par("Edad", "30-39", None)]))])


class Conexion:
    def __enter__(self): return self
    def __exit__(self, *_): return False


@pytest.fixture
def ia(monkeypatch):
    def poner(respuesta):
        def proponer(*_):
            if isinstance(respuesta, Exception):
                raise respuesta
            return respuesta
        monkeypatch.setattr(modulo, "proponer", proponer)
        monkeypatch.setattr(modulo, "get_conn", lambda s: Conexion())
    return poner


def test_los_casos_del_proyecto_pasan_de_la_hoja_a_los_datos(synthetic_dir):
    for ruta in sorted((synthetic_dir / "casos").glob("*.json")):
        c = json.loads(ruta.read_text(encoding="utf-8"))
        d = datos_de_hoja(leer_hoja(crear_pdf(lineas_de(c)))).model_dump(mode="json")
        assert d["edad_rango"] == c["edad_rango"] and d["sexo"] == c["sexo"] and d["sintomas"] == c.get("sintomas", [])
        for campo in ("presion_intraocular_mmHg", "excavacion_papilar"):
            assert (d["examen"][campo] or {}) == {"OD": None, "OI": None} | c["examen"][campo] if c["examen"].get(campo) else not d["examen"][campo]


def test_devuelve_el_diagnostico_antes_que_los_casos_y_sin_bibliografia(ia):
    ia(PROPUESTA)
    estado, _, b = modulo.responder(get_settings(), "hoja-1", EJEMPLO)
    textos = [i["texto"] for i in b["items"]]
    assert estado == "lista" and textos[1] == "¿Es razonable proponerlo?" and "Hipopion" in textos
    assert b["casos"][0]["tablas"] == [["Diferencias", [["Edad", "30-39", "no consta"]]]]
    assert "bibliograf" not in json.dumps(b, ensure_ascii=False).lower()


@pytest.mark.parametrize("lineas", [
    ["Edad: 40 años", "Motivo de consulta: ve mal", "Teléfono: 11 4555 1234", "Correo: ana@example.com"], ["Sexo: F", "Agudeza visual OD: 20/20"]])
def test_una_hoja_con_datos_personales_o_incompleta_no_llega_a_la_ia(ia, lineas):
    ia(AssertionError("no debia consultarse a la IA"))
    estado, mensaje, b = modulo.responder(get_settings(), "hoja-1", crear_pdf(lineas))
    assert estado == "rechazada" and b is None and mensaje and "example" not in mensaje


def test_si_la_ia_no_responde_lo_dice(ia):
    ia(ErrorProveedor("detalle interno"))
    estado, mensaje, b = modulo.responder(get_settings(), "hoja-1", EJEMPLO)
    assert estado == "fallo" and "detalle interno" not in mensaje and b is None
