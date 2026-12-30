import json
import os
import uuid

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.assistant import router as modulo_router  # noqa: E402
from app.assistant import service  # noqa: E402
from app.assistant.schema import crear_formato  # noqa: E402
from app.assistant.service import datos_numerados, proponer  # noqa: E402
from app.cases import similar  # noqa: E402
from app.cases.load import cargar  # noqa: E402
from app.cases.schema import DatosClinicos  # noqa: E402
from app.cases.similar import crear_vectores  # noqa: E402
from app.db import conexion  # noqa: E402
from app.embeddings import DIMENSION, a_pgvector  # noqa: E402
from app.gateway.providers import ErrorProveedor  # noqa: E402
from app.gateway.service import RespuestaNoValida  # noqa: E402
from app.ingest.chunk import Fragmento, Seccion, guardar  # noqa: E402
from app.ingest.extract import guardar_paginas  # noqa: E402
from app.main import app  # noqa: E402
from app.migrate import apply_migrations  # noqa: E402
from app.search import bibliography  # noqa: E402

DIGEST = "a" * 64
UNO = [1.0] + [0.0] * (DIMENSION - 1)

DATOS = DatosClinicos(
    edad_rango="50-59", sexo="F", motivo_consulta="Dolor muy fuerte en el ojo derecho.", sintomas=["Halos"],
    examen={"presion_intraocular_mmHg": {"OD": 50, "OI": 17}, "gonioscopia": "Ángulo cerrado en OD"})


def hipotesis(nombre="Cierre angular agudo", **cambios):
    return {"diagnostico": nombre, "ojo": "OD", "a_favor": ["D5"], "en_contra": ["D6"],
            "esperable_que_no_consta": ["Pupila en midriasis media"],
            "casos_similares": ["C1"]} | cambios


def respuesta(*lista, **cambios):
    return {"estado": "borrador", "motivo_abstencion": None,
            "hipotesis": list(lista) or [hipotesis(), hipotesis("Uveítis anterior", casos_similares=[])],
            "datos_faltantes": ["Aspecto de la pupila"], "limitaciones": ["Pocos datos"]} | cambios


ABSTENCION = respuesta(estado="abstencion", motivo_abstencion="Datos contradictorios.") | {"hipotesis": []}


class Falso:
    nombre, modelo, es_local = "falso", "m", True

    def __init__(self, contesta=None, al_generar=None):
        self.contesta, self.al_generar, self.recibido = contesta or respuesta(), al_generar, []

    def version(self):
        return "v"

    def generar(self, instrucciones, datos, esquema):
        self.recibido.append((instrucciones, json.loads(datos), esquema))
        if self.al_generar:
            self.al_generar()
        if isinstance(self.contesta, Exception):
            raise self.contesta
        return json.dumps(self.contesta)


@pytest.fixture
def vacia(empty_db, monkeypatch):
    apply_migrations(empty_db)
    for modulo in (service, similar):
        monkeypatch.setattr(modulo, "embed_fragmentos", lambda _, t: [UNO for _ in t])
    for modulo in (service, bibliography):
        monkeypatch.setattr(modulo, "comprobar_modelo", lambda _: DIGEST)
    monkeypatch.setattr(bibliography, "embed_consulta", lambda *_: UNO)
    return empty_db


@pytest.fixture
def db(vacia, synthetic_dir):
    cargar(vacia, synthetic_dir / "casos", subir=lambda _: None)
    crear_vectores(vacia, "", DIGEST)
    doc = vacia.execute(
        "INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic, "
        "rights_status) VALUES ('bibliography', 'k', 's', 'a.pdf', false, 'open_access') RETURNING id").fetchone()[0]
    guardar_paginas(vacia, doc, ["Acute angle closure causes high pressure."], "original")
    vacia.execute("UPDATE ingest.documents SET pii_status = 'clean'")
    guardar(vacia, doc, [Seccion(0, "Libro", 1, "documento", None, 0, 1),
                         Seccion(1, "Discussion", 1, "encabezado", 0, 0, 1)],
            [Fragmento(1, 1, 1, "Acute angle closure causes high pressure.")])
    vacia.execute("INSERT INTO ingest.chunk_embeddings (chunk_id, model, model_digest, embedding) "
                  "SELECT id, 'm', %s, %s::vector FROM ingest.chunks", (DIGEST, a_pgvector(UNO)))
    vacia.execute("UPDATE ingest.documents SET stage = 'indexed'")
    vacia.commit()
    return vacia


def pedir(conn, modelo, datos=DATOS, **extra):
    return proponer(conn, "", modelo, datos, "local", **extra)


# --- Lo que se envia ---

def test_cada_dato_va_numerado_y_separado_por_ojo():
    d = datos_numerados(DATOS)
    assert list(d.values()) == [
        "Edad: 50-59 años", "Sexo: F", "Motivo de consulta: Dolor muy fuerte en el ojo derecho.", "Síntoma: Halos",
        "Presión intraocular OD: 50.0 mmHg", "Presión intraocular OI: 17.0 mmHg", "Gonioscopia: Ángulo cerrado en OD"]
    assert list(d) == [f"D{i}" for i in range(1, 8)]


def test_no_se_pierde_ningun_dato_del_caso(synthetic_dir):
    """Todo texto y toda medida de los 18 casos aparece en lo que recibe el modelo."""
    def hojas(x):
        if isinstance(x, dict):
            return [h for v in x.values() for h in hojas(v)]
        return [h for v in x for h in hojas(v)] if isinstance(x, list) else [] if x is None else [str(x)]

    rutas = sorted((synthetic_dir / "casos").glob("*.json"))
    assert rutas
    for ruta in rutas:
        datos = similar.datos_clinicos(json.loads(ruta.read_text(encoding="utf-8")))
        enviado = "\n".join(datos_numerados(datos).values())
        faltan = [h for h in hojas(datos.model_dump(mode="json")) if h not in enviado and h != "desconocido"]
        assert faltan == [], ruta.name


def test_contexto_y_traza(db):
    m = Falso()
    p = pedir(db, m)
    _, partes, _ = m.recibido[0]
    assert [x["referencia"] for x in partes] == ["CASO_ACTUAL", *(f"C{i + 1}" for i in range(len(p.casos_consultados)))]
    assert p.casos_consultados[0].diagnostico_confirmado in partes[1]["contenido"]
    guardado = dict(db.execute("SELECT label, reference FROM ai.run_sources WHERE run_id = %s",
                               (p.trazabilidad.run_id,)).fetchall())
    assert guardado["C1"] == p.casos_consultados[0].caso_id and not any(k.startswith("F") for k in guardado)
    assert guardado["CASO_ACTUAL"].startswith("consulta:")


def test_no_se_ofrece_el_propio_caso(db):
    primero = pedir(db, Falso()).casos_consultados[0].caso_id
    assert primero not in [c.caso_id for c in pedir(db, Falso(), excluir=primero).casos_consultados]


# --- Lo que se devuelve ---

def test_propuesta_con_evidencia_y_citas_reales(db):
    p = pedir(db, Falso())
    h, otra = p.hipotesis
    assert [(e.dato, e.explicacion) for e in h.a_favor] == [("Presión intraocular OD: 50.0 mmHg", None)]
    assert [(e.dato, e.explicacion) for e in h.en_contra] == [
        ("Presión intraocular OI: 17.0 mmHg", None), (None, "Pupila en midriasis media")]
    assert h.casos_similares == [p.casos_consultados[0].caso_id] and h.citas == [p.bibliografia[0].chunk_id]
    assert otra.casos_similares == [] and otra.citas == h.citas  # el unico fragmento de la base
    assert any("No es un diagnóstico" in a for a in p.avisos) and any("urgencia" in a for a in p.avisos)
    assert p.trazabilidad.modelo == "m" and p.trazabilidad.version_prompt == service.VERSION_PROMPT


@pytest.mark.parametrize("mala", [
    respuesta(hipotesis(citas=["F1"]), hipotesis("Otra")),  # el modelo no elige bibliografia
    respuesta(hipotesis(casos_similares=["C99"]), hipotesis("Otra")),
    respuesta(hipotesis(a_favor=["D99"]), hipotesis("Otra")),
    respuesta(hipotesis(a_favor=["NO_CONSTA"]), hipotesis("Otra")),
    respuesta(hipotesis(esperable_que_no_consta=["Lo mismo que en C99"]), hipotesis("Otra")),
    respuesta(hipotesis(a_favor=[{"dato": "D5", "explicacion": "Con texto propio."}]), hipotesis("Otra")),
    respuesta(limitaciones=["Según F7, faltan datos."]),
    respuesta(hipotesis(a_favor=[]), hipotesis("Otra")),
    respuesta(hipotesis(esperable_que_no_consta=[]), hipotesis("Otra")),
    respuesta(hipotesis()),
    respuesta(hipotesis(), hipotesis("CIERRE angular agudo")),
    respuesta(hipotesis(probabilidad=0.9), hipotesis("Otra")),
    respuesta(hipotesis(esperable_que_no_consta=["Dolor, 80 % de probabilidad"]), hipotesis("Otra")),
    respuesta(estado="abstencion", motivo_abstencion="x y"),
    ABSTENCION | {"motivo_abstencion": None}])
def test_se_descarta_una_respuesta_que_incumple_las_reglas(db, mala):
    with pytest.raises(RespuestaNoValida):
        pedir(db, Falso(mala))
    assert db.execute("SELECT status, output FROM ai.runs").fetchall() == [("failed", None)]


def test_un_porcentaje_clinico_no_es_una_probabilidad():
    f = crear_formato(["D1"], [])
    ok = hipotesis(a_favor=["D1"], en_contra=[], esperable_que_no_consta=["Hipopión en el 30 % de la cámara"],
                   casos_similares=[])
    assert f.model_validate(respuesta(ok, ok | {"diagnostico": "Otra"}))
    with pytest.raises(ValidationError):
        f.model_validate(respuesta(ok, ok | {"diagnostico": "Glaucoma, confianza 90%"}))


def test_un_dato_en_las_dos_listas_queda_solo_en_contra(db):
    h = pedir(db, Falso(respuesta(hipotesis(a_favor=["D5", "D4", "D5"], en_contra=["D4"]), hipotesis("Otra")))).hipotesis[0]
    assert [e.dato for e in h.a_favor] == ["Presión intraocular OD: 50.0 mmHg"] and h.en_contra[0].dato == "Síntoma: Halos"


def test_el_modelo_puede_abstenerse(db):
    p = pedir(db, Falso(ABSTENCION))
    assert (p.estado, p.motivo_abstencion, p.hipotesis) == ("abstencion", "Datos contradictorios.", [])


def test_sin_examen_se_abstiene_sin_preguntar_al_modelo(db):
    m = Falso()
    p = pedir(db, m, DatosClinicos(edad_rango="50-59", sexo="F", motivo_consulta="Ve mal.", examen={}))
    assert p.estado == "abstencion" and p.datos_faltantes and p.trazabilidad is None and m.recibido == []


def test_la_bibliografia_se_busca_por_cada_diagnostico(db, monkeypatch):
    pedidos = []

    def buscar(conn, url, pregunta, limite):
        pedidos.append(pregunta)
        return bibliography.buscar(conn, url, pregunta, limite)

    monkeypatch.setattr(service, "buscar", buscar)
    p = pedir(db, Falso())
    assert pedidos == [h.diagnostico for h in p.hipotesis]
    assert len(p.bibliografia) == 1  # la misma fuente en dos hipotesis se muestra una vez
    guardadas = db.execute("SELECT citations FROM clinical.consultations").fetchone()[0]
    assert guardadas == [[str(c) for c in h.citas] for h in p.hipotesis]


def test_sin_casos_ni_bibliografia_lo_dice(vacia):
    sin = [hipotesis(casos_similares=[]), hipotesis("Otra", casos_similares=[])]
    p = pedir(vacia, Falso(respuesta(*sin)))
    assert {"No hay casos anteriores suficientemente similares.", "No se encontró bibliografía relacionada."} <= set(p.avisos)
    with pytest.raises(RespuestaNoValida):
        pedir(vacia, Falso())


def test_no_cita_un_documento_marcado_mientras_respondia_el_modelo(db):
    def marcar():
        db.execute("UPDATE ingest.documents SET stage = 'original', pii_status = 'flagged'")

    p = pedir(db, Falso(al_generar=marcar))
    assert p.bibliografia == [] and p.hipotesis[0].citas == [] and any("No se encontró bibliografía" in a for a in p.avisos)


def test_el_modelo_no_recibe_bibliografia(db):
    m = Falso()
    pedir(db, m)
    assert "Acute angle closure" not in json.dumps(m.recibido[0][:2])


# --- API ---

CUERPO = {"synthetic": True, "datos": DATOS.model_dump(mode="json")}


@pytest.fixture
def cliente(db, monkeypatch):
    app.dependency_overrides[conexion] = lambda: db
    yield lambda modelo, cuerpo=CUERPO: (
        monkeypatch.setattr(modulo_router, "crear_proveedor", lambda _: modelo),
        TestClient(app).post("/assistant/differentials", json=cuerpo))[1]
    app.dependency_overrides.clear()


def test_api(cliente):
    r = cliente(Falso())
    assert r.status_code == 200
    j = r.json()
    abiertas = {b["chunk_id"] for b in j["bibliografia"]}
    assert set(j["hipotesis"][0]["citas"]) <= abiertas and uuid.UUID(j["trazabilidad"]["run_id"])


@pytest.mark.parametrize("cambio", [
    {"synthetic": False}, {"synthetic": 1}, {"datos": CUERPO["datos"] | {"motivo_consulta": "Soy ana@ejemplo.invalid"}},
    {"datos": CUERPO["datos"] | {"imagenes": [{"archivo": "a.png", "modalidad": "oct", "ojo": "OD"}]}}])
def test_api_rechaza_casos_no_admitidos(cliente, cambio):
    m = Falso()
    assert cliente(m, CUERPO | cambio).status_code == 422 and m.recibido == []


@pytest.mark.parametrize("contesta, codigo", [
    (ErrorProveedor("Ollama no responde"), 503), (respuesta(hipotesis(a_favor=["D99"]), hipotesis("Otra")), 502)])
def test_api_errores(cliente, contesta, codigo):
    assert cliente(Falso(contesta)).status_code == codigo


def test_api_dice_por_que_fallo_el_modelo(cliente):
    r = cliente(Falso(ErrorProveedor("la respuesta era demasiado larga y quedó cortada")))
    assert r.status_code == 503 and "quedó cortada" in r.json()["detail"]
