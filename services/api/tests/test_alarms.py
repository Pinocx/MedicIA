import json
import os
from pathlib import Path

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.assistant.alarms import detectar  # noqa: E402
from app.cases.schema import DatosClinicos  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import app  # noqa: E402

BASE = {"postgres_password": "x", "minio_root_user": "x", "minio_root_password": "x"}


def caso(motivo="Control.", edad="60-69", examen=None, **otros) -> DatosClinicos:
    return DatosClinicos(edad_rango=edad, sexo="F", motivo_consulta=motivo, examen=examen or {}, **otros)


def ids(*args, **kwargs) -> list[str]:
    return [a.id for a in detectar(caso(*args, **kwargs))]


@pytest.mark.parametrize("datos, esperado", [
    (dict(motivo="Dolor en la sien y pérdida súbita de visión.", edad="70-79"), "arteritis"),
    (dict(motivo="Se cansa al masticar.", examen={"fondo_de_ojo": {"OD": "Papila pálida e hinchada"}}), "arteritis"),
    (dict(motivo="Ve doble.", sintomas=["visión doble", "dolor de mandíbula"]), "arteritis"),
    (dict(examen={"presion_intraocular_mmHg": {"OI": 40}}), "presion"),
    (dict(motivo="Dolor y vómitos.", examen={"gonioscopia": "Ángulo cerrado en OD"}), "presion"),
    (dict(motivo="Una cortina le tapa la visión."), "retina"),
    (dict(motivo="Destellos y moscas volantes."), "retina"),
    (dict(motivo="Le cayó lejía."), "quimico"),
    (dict(motivo="Pelotazo en el ojo."), "trauma"),
    (dict(examen={"segmento_anterior": {"OD": "Úlcera corneal"}}), "cornea"),
    (dict(motivo="Dolor; duerme con lentes de contacto."), "cornea"),
    (dict(motivo="Fiebre y párpado hinchado.", edad="5-9"), "orbita"),
    (dict(motivo="Reflejo blanco en las fotos.", edad="0-4"), "leucocoria"),
    (dict(motivo="Visión doble y párpado caído.", edad="30-39"), "neurologica"),
    (dict(motivo="Dolor.", antecedentes=["cirugía de catarata hace 4 días"]), "endoftalmitis"),
    (dict(motivo="Dejó de ver de golpe."), "perdida_subita")])
def test_detecta(datos, esperado):
    assert esperado in ids(**datos)


@pytest.mark.parametrize("datos", [
    dict(motivo="Dolor en la sien.", edad="70-79"),  # sin sintoma visual
    dict(motivo="Reflejo blanco.", edad="40-49"),
    dict(examen={"presion_intraocular_mmHg": {"OD": 39.9}}),
    dict(motivo="Sin destellos ni moscas volantes."), dict(motivo="No tiene fiebre; párpado inflamado."),
    dict(motivo="Niega dolor. Usa lentes de contacto."), dict(motivo="Moscas volantes de siempre."),
    dict(examen={"fondo_de_ojo": {"OD": "Sin desgarros ni desprendimiento de retina"}}),
    dict(motivo="Pierde visión lentamente.")])
def test_no_detecta(datos):
    assert not {"arteritis", "leucocoria", "presion", "retina", "orbita", "cornea", "perdida_subita"} & set(ids(**datos))


def test_la_arteritis_depende_de_la_edad_pero_la_perdida_subita_avisa_igual():
    motivo = "Dolor en la sien y pérdida súbita de visión."
    assert ids(motivo, "20-29") == ["perdida_subita"] and ids(motivo, "50-59") == ["arteritis"]


def test_la_negacion_no_alcanza_a_lo_que_sigue():
    assert ids("Sin dolor, pero con una cortina en la visión.") == ["retina"]
    assert ids("Sin fiebre. Dolor y lentes de contacto.") == ["cornea"]


def test_cita_los_datos_tal_como_se_escribieron():
    a, = detectar(caso("Le cayó LEJÍA."))
    assert a.datos == ["Le cayó LEJÍA."]


def test_consultas_sinteticas_con_urgencia():
    """Las reglas se escribieron con estos casos a la vista: comprueba el codigo, no su valor clinico."""
    carpeta = Path(os.environ.get("TEST_DATA_DIR", "/data/synthetic")) / "casos"
    marcados = {c["id"] for f in carpeta.glob("CASO*.json") for c in [json.loads(f.read_text(encoding="utf-8"))]
                if detectar(DatosClinicos(**{k: v for k, v in c.items() if k in DatosClinicos.model_fields}))}
    assert marcados == {"CASO-SYN-0003", "CASO-SYN-0006", "CASO-SYN-0016"}


# --- Endpoint ---

@pytest.fixture
def cliente(monkeypatch):
    def con(**ajustes):
        monkeypatch.setattr("app.assistant.router.get_settings", lambda: Settings(**BASE, **ajustes))
        return TestClient(app)
    return con


def pedir(cliente, motivo="Le cayó lejía.", **otros):
    datos = caso(motivo).model_dump(mode="json")
    return cliente.post("/assistant/alarms", json={"synthetic": True, "datos": datos} | otros)


def test_apagado_hasta_que_lo_apruebe_un_especialista(cliente):
    r = pedir(cliente())
    assert r.status_code == 403 and "especialista" in r.text


def test_encendido_responde_con_aviso_tambien_sin_alarmas(cliente):
    c = cliente(alarms_draft=True)
    assert [a["id"] for a in pedir(c).json()["alarmas"]] == ["quimico"]
    vacio = pedir(c, "Control.").json()
    assert vacio["alarmas"] == [] and "no descarta" in vacio["aviso"] and vacio["version"].startswith("borrador")


def test_solo_casos_sinteticos_y_sin_datos_personales(cliente):
    c = cliente(alarms_draft=True)
    assert pedir(c, synthetic=False).status_code == 422
    assert pedir(c, "Escribir a ana@ejemplo.invalid").status_code == 422


# --- Fallos encontrados al medir con consultas nuevas ---

@pytest.mark.parametrize("motivo, esperado", [
    ("De repente no ve con el ojo derecho.", ["perdida_subita"]), ("Se despertó sin ver.", ["perdida_subita"]),
    ("No ve bien de lejos desde ayer.", []), ("No ve doble desde hoy.", []),
    ("Láser por desgarro de retina hace diez años.", []),
    ("Operado hace diez años, ahora ve una cortina.", ["retina"]),
    ("De golpe el ojo se puso rojo.", [])])
def test_no_ve_es_un_sintoma_y_lo_antiguo_no_es_una_alarma(motivo, esperado):
    assert ids(motivo) == esperado


def test_medir_cuenta_urgencias_y_falsas_alarmas():
    from app.tools.evaluate_alarms import medir

    def c(id, esperada, motivo):
        return {"id": id, "esperada": esperada, "datos": caso(motivo).model_dump(mode="json")}

    r = medir([c("1", "quimico", "Le cayó lejía."), c("2", "retina", "Le cayó lejía."), c("3", "retina", "Control."),
               c("4", None, "Control."), c("5", None, "Le cayó lejía.")])
    assert (r["urgencias"], r["avisa"], r["exacta"], r["sin_urgencia"], r["falsas"]) == (3, 2, 1, 2, 1)
    assert [f[0] for f in r["fallos"]] == ["2", "3", "5"]


# --- Lista de si o no ---

def test_las_preguntas_cubren_todas_las_alarmas():
    import re

    import app.assistant.alarms as modulo
    codigo = Path(modulo.__file__).read_text(encoding="utf-8")
    assert set(re.findall(r'agregar\("(\w+)"', codigo)) == set(modulo.PREGUNTAS)
    for p in modulo.PREGUNTAS.values():
        assert p["pregunta"].endswith("?") and p["sospecha"] in codigo


def test_preguntas_apagadas_o_visibles(cliente):
    assert cliente().get("/assistant/alarms/questions").status_code == 403
    r = cliente(alarms_draft=True).get("/assistant/alarms/questions").json()
    assert len(r) == 11 and set(r[0]) == {"id", "pregunta"}


def test_un_si_avisa_aunque_el_texto_no_diga_nada(cliente):
    r = pedir(cliente(alarms_draft=True), "Control.", respuestas={"quimico": True, "retina": False}).json()
    assert [a["id"] for a in r["alarmas"]] == ["quimico"] and "Respuesta «sí»" in r["alarmas"][0]["datos"][0]
    assert len(r["sin_responder"]) == 9


def test_sin_responder_no_es_un_no(cliente):
    r = pedir(cliente(alarms_draft=True), "Control.").json()
    assert r["alarmas"] == [] and len(r["sin_responder"]) == 11


def test_un_no_no_borra_lo_que_consta(cliente):
    a, = pedir(cliente(alarms_draft=True), respuestas={"quimico": False}).json()["alarmas"]
    assert a["datos"][0] == "Le cayó lejía." and "conviene revisarlo" in a["datos"][1]


@pytest.mark.parametrize("respuestas", [{"otra": True}, {"quimico": None}, {"quimico": "si"}])
def test_respuestas_no_validas(cliente, respuestas):
    assert pedir(cliente(alarms_draft=True), respuestas=respuestas).status_code == 422
