"""Proveedores externos y tope de gasto (ADR-0012). Ninguna prueba sale a internet."""
import io
import json
import os
import socket
import urllib.error
import urllib.request
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

from app.assistant import router as modulo_router
from app.assistant.schema import crear_formato
from app.config import Settings
from app.db import conexion
from app.gateway import external
from app.gateway.budget import gasto_del_mes
from app.gateway.external import EXTERNOS, MAX_SALIDA_EXTERNA, Uso, esquema_para_anthropic
from app.gateway.policy import TipoDato
from app.gateway.providers import ErrorProveedor, crear_proveedor
from app.gateway.service import EnvioBloqueado, Parte, RespuestaNoValida, Tarea, TopeDeGasto, ejecutar
from app.main import app
from app.migrate import apply_migrations

BASE = {"postgres_password": "x", "minio_root_user": "x", "minio_root_password": "x"}
MODELOS = {"anthropic": "claude-sonnet-5-6", "openai": "gpt-6.2-sol"}


class Eco(BaseModel):
    valor: int


TAREA = Tarea("eco", "v1", "Instrucciones.", Eco)
CASO = Parte(TipoDato.CASO_SINTETICO, "CASO-SYN-0001", "Dolor ocular.")


def respuesta(nombre, texto='{"valor": 1}', entrada=1000, salida=500, fin=None):
    uso = {"input_tokens": entrada, "output_tokens": salida}
    if nombre == "anthropic":
        return {"stop_reason": fin or "end_turn", "usage": uso,
                "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": texto}]}
    return {"status": fin or "completed", "usage": uso, "output": [
        {"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": texto}]}]}


@pytest.fixture(autouse=True)
def red(monkeypatch):
    """Reemplaza la salida a internet y guarda lo que se habria enviado."""
    class Red:
        pedidos, contesta = [], None

    r = Red()
    r.pedidos = []

    def abrir(peticion):
        r.pedidos.append(peticion)
        if isinstance(r.contesta, Exception):
            raise r.contesta
        return io.BytesIO(r.contesta if isinstance(r.contesta, bytes) else json.dumps(r.contesta).encode())

    monkeypatch.setattr(external, "_abrir", abrir)
    return r


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def crear(nombre="anthropic", limite="5"):
    return EXTERNOS[nombre]("clave-de-prueba", MODELOS[nombre], Decimal(limite))


def fila(db):
    return db.execute("SELECT status, input_tokens, output_tokens, cost_usd FROM ai.runs "
                      "ORDER BY created_at DESC LIMIT 1").fetchone()


# --- Apagados por defecto ---

def test_apagados_por_defecto():
    s = Settings(**BASE)
    assert (s.ai_provider, s.ai_external_enabled, s.ai_monthly_limit_usd) == ("ollama", False, 0)
    with pytest.raises(ErrorProveedor, match="apagados"):
        crear_proveedor(Settings(**BASE, ai_provider="openai", ai_model="gpt-6.2-sol", openai_api_key="c"))


@pytest.mark.parametrize("nombre", EXTERNOS)
def test_exige_clave_y_un_modelo_con_precio(nombre):
    base = BASE | {"ai_provider": nombre, "ai_external_enabled": "sí"}
    with pytest.raises(ErrorProveedor, match="falta la clave"):
        crear_proveedor(Settings(**base, ai_model=MODELOS[nombre]))
    con_clave = base | {f"{nombre}_api_key": "secreta-123"}
    with pytest.raises(ErrorProveedor, match="no tiene precio"):
        crear_proveedor(Settings(**con_clave, ai_model="qwen3.8:27b"))
    s = Settings(**con_clave, ai_model=MODELOS[nombre], ai_monthly_limit_usd="2,50")
    p = crear_proveedor(s)
    assert (p.nombre, p.es_local, p.limite_mensual) == (nombre, False, Decimal("2.50"))
    assert "secreta" not in repr(s)


@pytest.mark.parametrize("malo", ["-1", "nan", "inf", "cinco"])
def test_un_tope_no_valido_impide_arrancar(malo):
    with pytest.raises(ValueError):
        Settings(**BASE, ai_monthly_limit_usd=malo)


def test_sin_tope_no_se_envia_nada(db, red):
    with pytest.raises(TopeDeGasto):
        ejecutar(db, crear(limite="0"), TAREA, [CASO], "local")
    assert red.pedidos == [] and fila(db) == ("blocked", None, None, None)


# --- Envio ---

def test_peticion_a_anthropic(red):
    red.contesta = respuesta("anthropic")
    assert crear().generar("instr", "datos", {"type": "object"}) == '{"valor": 1}'
    p, cuerpo = red.pedidos[0], json.loads(red.pedidos[0].data)
    assert p.full_url == "https://api.anthropic.com/v1/messages" and p.get_method() == "POST"
    assert p.get_header("X-api-key") == "clave-de-prueba" and p.get_header("Anthropic-version")
    assert cuerpo["system"] == "instr" and cuerpo["messages"] == [{"role": "user", "content": "datos"}]
    assert cuerpo["output_config"]["format"]["type"] == "json_schema" and "temperature" not in cuerpo


def test_peticion_a_openai(red):
    red.contesta = respuesta("openai")
    assert crear("openai").generar("instr", "datos", {"type": "object"}) == '{"valor": 1}'
    p, cuerpo = red.pedidos[0], json.loads(red.pedidos[0].data)
    assert p.full_url == "https://api.openai.com/v1/responses"
    assert p.get_header("Authorization") == "Bearer clave-de-prueba"
    assert cuerpo["store"] is False and cuerpo["text"]["format"]["strict"] is True
    assert [m["role"] for m in cuerpo["input"]] == ["system", "user"]


def test_no_sigue_redirecciones():
    assert external._SinRedirecciones().redirect_request(None, None, 302, "", {}, "https://ejemplo.invalid") is None


def test_el_esquema_para_anthropic_no_lleva_limites_de_lista():
    original = crear_formato(["D1", "D2"], []).model_json_schema()
    antes = json.dumps(original)
    e = esquema_para_anthropic(original)
    assert "maxItems" not in json.dumps(e) and json.dumps(original) == antes
    h = e["$defs"]["Hipotesis"]["properties"]
    assert "como máximo 6" in h["a_favor"]["description"] and "siempre vacía" in h["casos_similares"]["description"]
    assert esquema_para_anthropic({"type": "array", "minItems": 2}) == {
        "type": "array", "description": "Lista: al menos 2 elementos."}


def test_un_caso_real_o_un_libro_no_salen(db, red):
    for tipo in (TipoDato.CASO_REAL, TipoDato.IMAGEN_REAL, TipoDato.BIBLIOGRAFIA_REAL):
        with pytest.raises(EnvioBloqueado):
            ejecutar(db, crear(), TAREA, [CASO, Parte(tipo, "x", "texto")], "local")
    assert red.pedidos == [] and gasto_del_mes(db) == 0


# --- Costo ---

@pytest.mark.parametrize("nombre, esperado", [("anthropic", "0.007"), ("openai", "0.0075")])
def test_guarda_lo_consumido(db, red, nombre, esperado):
    red.contesta = respuesta(nombre)
    r = ejecutar(db, crear(nombre), TAREA, [CASO], "local")
    assert r.contenido == Eco(valor=1) and r.proveedor == nombre
    assert fila(db) == ("completed", 1000, 500, Decimal(esperado)) and gasto_del_mes(db) == Decimal(esperado)


def test_el_maximo_cubre_una_respuesta_entera():
    p = crear()
    maximo = p.costo_maximo("ñ" * 100, "datos", {})
    assert maximo > p.costo(Uso(200, MAX_SALIDA_EXTERNA))
    with pytest.raises(ErrorProveedor, match="demasiado larga"):
        p.costo_maximo("x" * 200_000, "", {})


def test_el_maximo_queda_reservado_antes_de_enviar(db, red, monkeypatch):
    red.contesta = respuesta("anthropic")
    p, visto = crear(), []
    original = p.generar
    monkeypatch.setattr(p, "generar", lambda *a: (visto.append(fila(db)), original(*a))[1])
    ejecutar(db, p, TAREA, [CASO], "local")
    assert visto[0][0] == "started" and visto[0][3] > fila(db)[3]


def anotar(db, costo, hace="0 days"):
    db.execute("INSERT INTO ai.runs (task, prompt_version, provider, model, is_local, data_types, status, reason, "
               "cost_usd, created_at) VALUES ('t', '1', 'openai', 'm', false, '{caso_sintetico}', 'failed', 'x', %s, "
               "now() - %s::interval)", (costo, hace))


def test_se_detiene_antes_de_pasar_el_tope(db, red):
    red.contesta = respuesta("anthropic")
    anotar(db, 100, "32 days")  # lo de otro mes no cuenta
    anotar(db, Decimal("4.5"))
    ejecutar(db, crear(), TAREA, [CASO], "local")
    anotar(db, Decimal("0.4"))  # quedan menos de 10 centavos, y la consulta podria costar unos 16
    with pytest.raises(TopeDeGasto, match="van USD 4.91 de 5.00"):
        ejecutar(db, crear(), TAREA, [CASO], "local")
    assert len(red.pedidos) == 1 and fila(db)[0] == "blocked"


def test_dos_envios_a_la_vez_no_pasan_juntos(db):
    """Mientras uno decide, el otro espera el cerrojo."""
    from app.gateway.budget import motivo_por_tope
    with psycopg.connect(db.info.dsn, password=db.info.password) as otra, db.transaction():
        assert motivo_por_tope(db, Decimal(5), Decimal(1)) is None
        otra.execute("SET lock_timeout = '200ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            motivo_por_tope(otra, Decimal(5), Decimal(1))


def error_http(codigo):
    return urllib.error.HTTPError("https://ejemplo.invalid", codigo, "texto interno", {}, io.BytesIO(b"caso"))


@pytest.mark.parametrize("falla, cobrado", [
    (error_http(401), False), (error_http(429), False), (error_http(500), True), (TimeoutError("texto interno"), True),
    (urllib.error.URLError(socket.gaierror()), False), (b"no es json", True), ({"otra": "cosa"}, True)])
def test_un_fallo_solo_cuenta_si_pudo_cobrarse(db, red, falla, cobrado):
    red.contesta = falla
    with pytest.raises(ErrorProveedor) as e:
        ejecutar(db, crear(), TAREA, [CASO], "local")
    assert "texto interno" not in str(e.value) and "clave-de-prueba" not in str(e.value)
    assert fila(db)[0] == "failed" and (gasto_del_mes(db) > 0) is cobrado


@pytest.mark.parametrize("nombre, fin", [("anthropic", "max_tokens"), ("anthropic", "refusal"),
                                         ("anthropic", "schema_enforcement_failed"), ("openai", "incomplete"),
                                         ("openai", "failed")])
def test_una_respuesta_sin_terminar_se_descarta_y_se_cuenta(db, red, nombre, fin):
    red.contesta = respuesta(nombre, fin=fin)
    with pytest.raises(ErrorProveedor):
        ejecutar(db, crear(nombre), TAREA, [CASO], "local")
    assert fila(db)[:3] == ("failed", 1000, 500)


def test_openai_puede_negarse(red):
    red.contesta = respuesta("openai")
    red.contesta["output"][1]["content"] = [{"type": "refusal", "refusal": "no"}]
    with pytest.raises(ErrorProveedor, match="se negó"):
        crear("openai").generar("i", "d", {})


def test_un_formato_equivocado_tambien_se_cuenta(db, red):
    red.contesta = respuesta("anthropic", texto='{"valor": "x"}')
    with pytest.raises(RespuestaNoValida):
        ejecutar(db, crear(), TAREA, [CASO], "local")
    assert fila(db) == ("failed", 1000, 500, Decimal("0.007"))


def test_la_base_no_admite_un_envio_externo_sin_costo(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("INSERT INTO ai.runs (task, prompt_version, provider, model, is_local, data_types, status) "
                   "VALUES ('t', '1', 'p', 'm', false, '{caso_sintetico}', 'started')")


# --- Pantalla ---

def test_la_pantalla_avisa_que_el_caso_sale(db, monkeypatch):
    s = Settings(**BASE, ai_provider="anthropic", ai_model="claude-sonnet-5-6", ai_monthly_limit_usd="5")
    monkeypatch.setattr(modulo_router, "get_settings", lambda: s)
    app.dependency_overrides[conexion] = lambda: db
    try:
        c = TestClient(app)
        assert c.get("/assistant/differentials/status").json() == {
            "en_pantalla": False, "modelo": "claude-sonnet-5-6", "externo": "anthropic"}
        g = c.get("/assistant/spending").json()
        assert (float(g["mes_usd"]), float(g["limite_usd"])) == (0, 5)
    finally:
        app.dependency_overrides.clear()
