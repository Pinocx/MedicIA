import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from test_assistant import ABSTENCION, respuesta  # fija antes las variables de entorno

from app.db import conexion
from app.main import app
from app.migrate import apply_migrations

GLAUCOMA = {"diagnostico": "Glaucoma agudo por cierre angular", "ojo": "OD"}
ACEPTA_Y_RECHAZA = {"decisiones": [{"hipotesis": 1, "decision": "aceptada"},
                                   {"hipotesis": 2, "decision": "rechazada", "motivo": "No hay células en la cámara."}],
                    "diagnostico_final": GLAUCOMA}


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


@pytest.fixture
def cliente(db):
    app.dependency_overrides[conexion] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def crear(db, salida=None, estado="completed", tarea="diagnosticos_diferenciales") -> uuid.UUID:
    salida = salida or respuesta()
    id = db.execute(
        "INSERT INTO ai.runs (task, prompt_version, provider, model, is_local, data_types, status, reason, output) "
        "VALUES (%s, '2', 'falso', 'm', true, '{caso_sintetico}', %s, %s, %s) RETURNING id",
        (tarea, estado, "x" if estado == "failed" else None,
         Jsonb(salida) if estado == "completed" else None)).fetchone()[0]
    db.commit()
    return id


def enviar(cliente, run, revision):
    return cliente.post(f"/assistant/differentials/{run}/reviews", json=revision)


def test_guarda_la_decision_junto_a_la_propuesta(db, cliente):
    run = crear(db)
    antes = db.execute("SELECT output FROM ai.runs").fetchone()
    r = enviar(cliente, run, ACEPTA_Y_RECHAZA)
    assert r.status_code == 201, r.text
    x = r.json()
    assert [h["diagnostico"] for h in x["propuesta"]] == ["Cierre angular agudo", "Uveítis anterior"]
    assert [d["decision"] for d in x["revisiones"][0]["decisiones"]] == ["aceptada", "rechazada"]
    assert x["revisiones"][0]["diagnostico_final"] == GLAUCOMA
    assert db.execute("SELECT output FROM ai.runs").fetchone() == antes
    assert cliente.get(f"/assistant/differentials/{run}/reviews").json() == x


def test_corregirse_agrega_otra_revision_y_conserva_la_anterior(db, cliente):
    run = crear(db)
    enviar(cliente, run, ACEPTA_Y_RECHAZA)
    otra = {"decisiones": [{"hipotesis": 1, "decision": "editada", "correccion": GLAUCOMA | {"ojo": "ambos"}},
                           {"hipotesis": 2, "decision": "rechazada"}]}
    revisiones = enviar(cliente, run, otra).json()["revisiones"]
    assert [r["decisiones"][0]["decision"] for r in revisiones] == ["aceptada", "editada"]
    assert revisiones[1]["decisiones"][0]["correccion"]["ojo"] == "ambos" and revisiones[1]["diagnostico_final"] is None


@pytest.mark.parametrize("decisiones", [
    [], [{"hipotesis": 1, "decision": "aceptada"}],
    [{"hipotesis": 1, "decision": "aceptada"}] * 2,
    [{"hipotesis": i, "decision": "aceptada"} for i in (1, 2, 3)],
    [{"hipotesis": 1, "decision": "editada"}, {"hipotesis": 2, "decision": "aceptada"}],
    [{"hipotesis": 1, "decision": "aceptada", "correccion": GLAUCOMA}, {"hipotesis": 2, "decision": "aceptada"}],
    [{"hipotesis": 1, "decision": "editada", "correccion": {"diagnostico": "Cierre angular agudo", "ojo": "OD"}},
     {"hipotesis": 2, "decision": "aceptada"}],
    [{"hipotesis": 1, "decision": "pendiente"}, {"hipotesis": 2, "decision": "aceptada"}]])
def test_exige_una_decision_clara_para_cada_hipotesis(db, cliente, decisiones):
    assert enviar(cliente, crear(db), {"decisiones": decisiones, "diagnostico_final": GLAUCOMA}).status_code == 422
    assert db.execute("SELECT count(*) FROM ai.reviews").fetchone() == (0,)


def test_una_abstencion_tambien_se_revisa(db, cliente):
    run = crear(db, ABSTENCION)
    assert enviar(cliente, run, {"decisiones": []}).status_code == 422
    assert enviar(cliente, run, {"decisiones": [], "diagnostico_final": GLAUCOMA}).status_code == 201


def test_rechaza_datos_personales_sin_guardarlos(db, cliente):
    r = enviar(cliente, crear(db), ACEPTA_Y_RECHAZA | {"comentario": "Avisar a persona@ejemplo.invalid"})
    assert r.status_code == 422 and "persona@" not in r.text
    assert db.execute("SELECT count(*) FROM ai.reviews").fetchone() == (0,)


@pytest.mark.parametrize("cambios", [{"estado": "failed"}, {"estado": "started"}, {"tarea": "otra"}])
def test_solo_se_revisan_propuestas_terminadas(db, cliente, cambios):
    run = crear(db, **cambios)
    assert enviar(cliente, run, ACEPTA_Y_RECHAZA).status_code == 404
    assert cliente.get(f"/assistant/differentials/{uuid.uuid4()}/reviews").status_code == 404


@pytest.mark.parametrize("sql", ["UPDATE ai.reviews SET comment = 'x'", "UPDATE ai.runs SET output = '{}'",
                                 "DELETE FROM ai.runs"])
def test_la_base_impide_cambiar_lo_registrado(db, cliente, sql):
    enviar(cliente, crear(db), ACEPTA_Y_RECHAZA)
    with pytest.raises(psycopg.errors.IntegrityError):
        db.execute(sql)
    db.rollback()


def test_revisar_no_crea_un_caso_anterior(db, cliente):
    enviar(cliente, crear(db), ACEPTA_Y_RECHAZA)
    assert db.execute("SELECT count(*) FROM clinical.cases").fetchone() == (0,)
