import json
import os

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.cases import router as modulo_router  # noqa: E402
from app.cases import similar  # noqa: E402
from app.cases.compare import (UMBRAL, agudeza_logmar, comparar, mismo_dato, puntuar,  # noqa: E402
                               texto_clinico)
from app.cases.load import cargar, guardar_caso, leer_caso  # noqa: E402
from app.cases.schema import DatosClinicos  # noqa: E402
from app.cases.similar import crear_vectores, datos_clinicos  # noqa: E402
from app.db import conexion  # noqa: E402
from app.embeddings import DIMENSION  # noqa: E402
from app.main import app  # noqa: E402
from app.migrate import apply_migrations  # noqa: E402

DIGEST = "a" * 64


def vector(textos):
    """Un eje por tema: los textos de temas distintos son perpendiculares."""
    def eje(t):
        return 2 if "ajeno" in t else 0 if "dolor" in t.lower() else 1
    return [[1.0 if i == eje(t) else 0.0 for i in range(DIMENSION)] for t in textos]


def datos(**cambios) -> DatosClinicos:
    base = {"edad_rango": "60-69", "sexo": "F", "motivo_consulta": "Dolor ocular.", "examen": {}}
    return DatosClinicos(**{**base, **cambios})


def pio(od, oi=None):
    return {"presion_intraocular_mmHg": {"OD": od, "OI": oi}}


@pytest.fixture
def recibidos(monkeypatch):
    textos = []

    def falso(_, t):
        textos.extend(t)
        return vector(t)

    monkeypatch.setattr(similar, "embed_fragmentos", falso)
    monkeypatch.setattr(modulo_router, "embed_fragmentos", falso)
    monkeypatch.setattr(modulo_router, "comprobar_modelo", lambda _: DIGEST)
    return textos


@pytest.fixture
def db(empty_db, synthetic_dir, recibidos):
    apply_migrations(empty_db)
    cargar(empty_db, synthetic_dir / "casos", subir=lambda _: None)
    crear_vectores(empty_db, "", DIGEST)
    return empty_db


@pytest.fixture
def cliente(db):
    app.dependency_overrides[conexion] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def caso(synthetic_dir, n):
    return json.loads((synthetic_dir / "casos" / f"CASO-SYN-{n:04}.json").read_text(encoding="utf-8"))


def consulta(cliente, d, **extra):
    return cliente.post("/cases/similar", json={"synthetic": True, "datos": d, **extra})


def clinicos(c):
    return datos_clinicos(c).model_dump(mode="json")


# --- Comparacion ---

@pytest.mark.parametrize("texto, valor", [
    ("20/20", 0), ("20/200", 1), ("6/60", 1), ("20/200 con corrección", 1), ("0,1", 1), ("1.0", 0),
    ("cuenta dedos", 1.9), ("movimiento de manos", 2.3), ("percepción de luz", 2.7), ("no percibe luz", 3),
    ("mala", None), ("", None), (None, None), ("20/0", None), ("0.0", None)])
def test_agudeza(texto, valor):
    r = agudeza_logmar(texto)
    assert r is None if valor is None else r == pytest.approx(valor)


def test_el_lado_afectado_no_cambia_la_puntuacion():
    assert puntuar(.6, datos(examen=pio(50, 15)), datos(examen=pio(15, 50))) == \
           puntuar(.6, datos(examen=pio(50, 15)), datos(examen=pio(50, 15)))


def test_un_valor_normal_compartido_pesa_menos_que_uno_alterado():
    normal = puntuar(.4, datos(examen=pio(15)), datos(examen=pio(15)))
    assert puntuar(.4, datos(), datos()) < normal < puntuar(.4, datos(examen=pio(30)), datos(examen=pio(30)))


def test_los_datos_que_faltan_no_cuentan_ni_a_favor_ni_en_contra():
    assert puntuar(.6, datos(examen=pio(30)), datos()) == puntuar(.6, datos(), datos())


def test_el_diagnostico_y_lo_posterior_no_llegan_al_modelo(db, synthetic_dir, recibidos):
    assert len(recibidos) == 18
    c = caso(synthetic_dir, 3)
    enviado = next(t for t in recibidos if c["motivo_consulta"] in t)
    for campo in ("diagnostico_confirmado", "forma_confirmacion", "plan", "resultado"):
        assert c[campo] not in enviado
    assert "halos alrededor de las luces" in enviado


@pytest.mark.parametrize("a, b, igual", [
    ("hipertensión arterial", "Hipertension arterial", True), ("diabetes tipo 2", "diabetes tipo 1 de 25 años", False),
    ("diabetes tipo 2", "diabetes tipo 2 sin retinopatía", False), ("drusas", "sin drusas", False),
    ("dolor lumbar", "dolor ocular", False), ("de la", "de la", False)])
def test_mismo_dato(a, b, igual):
    assert mismo_dato(a, b) is igual and mismo_dato(b, a) is igual


def test_muestra_coincidencias_diferencias_y_lo_que_falta():
    r = comparar(datos(sintomas=["halos", "fotofobia"], examen={**pio(50, 15), "agudeza_visual": {"OD": "20/200"}}),
                 datos(edad_rango="20-29", sintomas=["halos"], antecedentes=["asma"],
                       examen={**pio(16, 54), "gonioscopia": "ángulo cerrado"}))
    assert [(p.campo, p.consulta, p.caso) for p in r.coincidencias] == [
        ("sexo", "F", "F"), ("presión intraocular (mmHg)", "OD: 50.0; OI: 15.0", "OD: 16.0; OI: 54.0"),
        ("síntoma", "halos", "halos")]
    assert [(p.campo, p.consulta, p.caso) for p in r.diferencias] == [
        ("edad", "60-69", "20-29"), ("síntoma", "fotofobia", None), ("antecedente", None, "asma")]
    assert [p.campo for p in r.sin_datos] == ["agudeza visual"]
    assert ("gonioscopia", None, "ángulo cerrado") in [(p.campo, p.consulta, p.caso) for p in r.texto_libre]


def test_cruzar_el_limite_normal_es_una_diferencia():
    r = comparar(datos(examen=pio(20)), datos(examen=pio(23)))
    assert "presión intraocular (mmHg)" in [p.campo for p in r.diferencias]


# --- Base y API ---

def test_devuelve_el_caso_parecido_sin_mostrar_puntuacion(cliente, synthetic_dir):
    d = clinicos(caso(synthetic_dir, 3)) | {"edad_rango": "50-59"}
    r = consulta(cliente, d)
    assert r.status_code == 200
    cuerpo = r.json()
    primero = cuerpo["casos"][0]
    assert primero["caso_id"] == "CASO-SYN-0003" and cuerpo["casos_consultados"] == 18 and cuerpo["avisos"] == []
    assert primero["diagnostico_confirmado"] == "Cierre angular primario agudo" and primero["forma_confirmacion"]
    assert primero["comparacion"]["coincidencias"]
    assert set(primero) == {"caso_id", "diagnostico_confirmado", "diagnostico_ojo", "forma_confirmacion", "comparacion", "imagenes"}


def test_nunca_se_devuelve_a_si_mismo(cliente, synthetic_dir):
    propio = clinicos(caso(synthetic_dir, 3))
    for r in (consulta(cliente, propio, limite=10),
              consulta(cliente, propio | {"edad_rango": "50-59"}, excluir_caso="CASO-SYN-0003", limite=10)):
        assert "CASO-SYN-0003" not in [c["caso_id"] for c in r.json()["casos"]]
        assert r.json()["casos_consultados"] == 17


def test_avisa_si_no_hay_similares(cliente):
    d = datos(motivo_consulta="Tema ajeno.").model_dump(mode="json")
    cuerpo = consulta(cliente, d).json()
    assert cuerpo["casos"] == [] and cuerpo["avisos"] == ["No hay casos suficientemente similares."]


def test_un_caso_modificado_no_usa_su_vector_viejo(db, cliente, synthetic_dir, tmp_path):
    c = caso(synthetic_dir, 3) | {"evolucion": "Otra."}
    f = tmp_path / "CASO-SYN-0003.json"
    f.write_text(json.dumps(c), encoding="utf-8")
    guardar_caso(db, leer_caso(f), update=True)
    db.commit()
    cuerpo = consulta(cliente, datos(examen=pio(54)).model_dump(mode="json")).json()
    assert cuerpo["casos_consultados"] == 17 and any("falta su vector" in a for a in cuerpo["avisos"])
    assert crear_vectores(db, "", DIGEST) == 1 and crear_vectores(db, "", DIGEST) == 0


def test_no_muestra_casos_con_posibles_datos_personales(db, cliente):
    db.execute("UPDATE clinical.cases SET pii_status = 'flagged'")
    db.commit()
    assert consulta(cliente, datos().model_dump(mode="json")).json()["casos_consultados"] == 0


@pytest.mark.parametrize("cambio", [{"synthetic": False}, {"synthetic": 1}, {"limite": 0}, {"diagnostico": "x"}])
def test_rechaza_consultas_no_validas(cliente, cambio):
    cuerpo = {"synthetic": True, "datos": datos().model_dump(mode="json")} | cambio
    assert cliente.post("/cases/similar", json=cuerpo).status_code == 422


def test_rechaza_datos_personales_e_imagenes_sin_llamar_al_modelo(cliente, recibidos):
    antes = len(recibidos)
    r = consulta(cliente, datos(evolucion="Escribir a persona@ejemplo.invalid").model_dump(mode="json"))
    assert r.status_code == 422 and "persona@" not in r.text
    con_imagen = datos(imagenes=[{"archivo": "a.png", "modalidad": "oct", "ojo": "OD"}]).model_dump(mode="json")
    assert consulta(cliente, con_imagen).status_code == 422
    assert len(recibidos) == antes


def test_sin_ollama_no_responde_a_medias(cliente, monkeypatch):
    def falla(_):
        raise OSError("cerrado")

    monkeypatch.setattr(modulo_router, "comprobar_modelo", falla)
    assert consulta(cliente, datos().model_dump(mode="json")).status_code == 503


def test_el_umbral_exige_mas_que_medidas_normales():
    iguales = {**pio(15), "agudeza_visual": {"OD": "20/20"}, "excavacion_papilar": {"OD": .3}}
    assert puntuar(.4, datos(examen=iguales), datos(examen=iguales)) < UMBRAL
    assert texto_clinico(datos(examen=iguales)) == "Dolor ocular."
