import uuid
from dataclasses import asdict

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from test_assistant import ABSTENCION, DATOS, Falso, db as con_contexto, pedir, respuesta, vacia  # noqa: F401 - fija antes las variables de entorno

from app.assistant import service
from app.assistant.reviews import abrir_guardada, en_orden, ver
from app.db import conexion
from app.gateway.providers import ErrorProveedor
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


@pytest.fixture
def cliente_con_contexto(con_contexto):
    app.dependency_overrides[conexion] = lambda: con_contexto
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


def test_el_caso_se_guarda_y_se_ve_junto_a_su_propuesta(con_contexto):
    p = pedir(con_contexto, Falso())
    v = ver(con_contexto, p.trazabilidad.run_id)
    assert v.caso == DATOS and v.propuesta[0].diagnostico == p.hipotesis[0].diagnostico
    with pytest.raises(psycopg.errors.IntegrityError):
        con_contexto.execute("UPDATE clinical.consultations SET data = '{}'")
    con_contexto.rollback()


@pytest.mark.parametrize("modelo", [Falso({"estado": "x"}), Falso(ErrorProveedor("sin respuesta"))])
def test_sin_propuesta_no_se_guarda_el_caso(con_contexto, modelo):
    with pytest.raises(RuntimeError):
        pedir(con_contexto, modelo)
    assert con_contexto.execute("SELECT count(*) FROM clinical.consultations").fetchone() == (0,)


def test_historial_del_mas_reciente_al_mas_antiguo(con_contexto, cliente_con_contexto):
    antigua = crear(con_contexto)
    crear(con_contexto, estado="failed")
    crear(con_contexto, tarea="otra")
    nueva = pedir(con_contexto, Falso()).trazabilidad.run_id
    enviar(cliente_con_contexto, nueva, ACEPTA_Y_RECHAZA)
    enviar(cliente_con_contexto, nueva, ACEPTA_Y_RECHAZA | {"diagnostico_final": GLAUCOMA | {"ojo": "OI"}})
    r = cliente_con_contexto.get("/assistant/differentials").json()
    assert [x["run_id"] for x in r] == [str(nueva), str(antigua)]
    assert r[0]["motivo_consulta"] == DATOS.motivo_consulta and r[0]["revisiones"] == 2
    assert r[0]["diagnostico_final"]["ojo"] == "OI"  # el de la revision vigente
    assert r[1]["motivo_consulta"] is None and r[1]["revisiones"] == 0 and r[1]["diagnostico_final"] is None
    assert len(cliente_con_contexto.get("/assistant/differentials?limite=1").json()) == 1
    assert cliente_con_contexto.get("/assistant/differentials?limite=0").status_code == 422
    detalle = cliente_con_contexto.get(f"/assistant/differentials/{nueva}/reviews").json()
    assert "Sexo: F" in detalle["caso_en_texto"]


def test_la_propuesta_guardada_conserva_sus_argumentos(con_contexto, cliente_con_contexto):
    p = pedir(con_contexto, Falso())
    ruta = f"/assistant/differentials/{p.trazabilidad.run_id}"
    r = cliente_con_contexto.get(ruta).json()
    esperado = [asdict(h) | {"citas": [str(c) for c in h.citas]} for h in p.hipotesis]
    assert r["hipotesis"] == esperado and r["datos_faltantes"] == p.datos_faltantes
    assert {c["caso_id"] for c in r["casos_consultados"]} == {c.caso_id for c in p.casos_consultados}
    assert [b["chunk_id"] for b in r["bibliografia"]] == [str(p.bibliografia[0].chunk_id)]
    assert not any("ya no están" in a for a in r["avisos"])
    con_contexto.execute("UPDATE ingest.documents SET stage = 'original', pii_status = 'flagged'")
    r = cliente_con_contexto.get(ruta).json()
    assert r["bibliografia"] == [] and r["hipotesis"][0]["citas"] == [] and any("ya no están" in a for a in r["avisos"])


def test_los_argumentos_no_dependen_de_la_numeracion_actual(con_contexto, monkeypatch):
    run = pedir(con_contexto, Falso()).trazabilidad.run_id
    monkeypatch.setattr(service, "datos_numerados", lambda _: {"D5": "Otro dato"})
    assert abrir_guardada(con_contexto, run).hipotesis[0].a_favor[0].dato == "Presión intraocular OD: 50.0 mmHg"
    assert ver(con_contexto, run).caso_en_texto[4] == "Presión intraocular OD: 50.0 mmHg"


def test_sin_el_caso_no_se_puede_abrir_para_revisar(db, cliente):
    assert cliente.get(f"/assistant/differentials/{crear(db)}").status_code == 404


def test_el_orden_de_los_datos_es_numerico():
    assert list(en_orden({"D10": "c", "D2": "b", "D1": "a"})) == ["D1", "D2", "D10"]


def test_la_base_rechaza_un_caso_real(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO clinical.consultations (run_id, is_synthetic, data, numbered_data) VALUES (%s, false, '{}', '{}')",
                   (crear(db),))
    db.rollback()


def test_una_propuesta_antigua_se_ve_sin_el_caso(db, cliente):
    assert cliente.get(f"/assistant/differentials/{crear(db)}/reviews").json()["caso"] is None


def test_revisar_no_crea_un_caso_anterior(db, cliente):
    enviar(cliente, crear(db), ACEPTA_Y_RECHAZA)
    assert db.execute("SELECT count(*) FROM clinical.cases").fetchone() == (0,)
