"""Revision en linea (ADR-0011)."""
import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.revision as paquete
from app.revision import almacen as modulo
from app.revision.almacen import Almacen
from app.revision.contenido import leer
from app.revision.exportar import exportar
from app.revision.main import MAX_CUERPO, crear_app
from app.tools.review_sheet import contenido

MD = "# T\n\n## Reglas a revisar\n\n| A | B | C |\n|---|---|---|\n| Una | Dolor | |\n\n## Preguntas para el especialista\n1. ¿Falta **alguna**?\n"
DATOS = {"edad_rango": "50-59", "sexo": "F", "motivo_consulta": "Ve mal.", "examen": {"agudeza_visual": {"OD": "20/20", "OI": None}}}
EVALUADOS = [{"id": "a-1", "synthetic": True, "datos": DATOS, "esperado": {"diagnostico": "secreto"}},
             {"id": "a-2", "synthetic": True, "datos": DATOS}]
REPORTE = {"modelo": "m", "casos": {
    "a-1": {"estado": "borrador", "hipotesis": [{
        "diagnostico": "Uveítis", "ojo": "OD", "citas": ["cita-privada"], "a_favor": [{"dato": "Síntoma: rojo", "explicacion": None}],
        "en_contra": [{"dato": None, "explicacion": "Sinequias"}]}]},
    "a-2": {"estado": "abstencion", "motivo_abstencion": "Pocos datos.", "hipotesis": []}}}


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    ruta = tmp_path / "contenido.json"
    ruta.write_text(json.dumps(contenido(MD, [], EVALUADOS, REPORTE)), encoding="utf-8")
    monkeypatch.setenv("REVISION_CONTENIDO", str(ruta))
    monkeypatch.setenv("REVISION_DATOS", str(tmp_path))
    return tmp_path


@pytest.fixture
def base(carpeta):
    return Almacen(carpeta / "revision.sqlite3")


def cliente(url="https://testserver"):
    return TestClient(crear_app(), base_url=url)


def dentro(base, rol="pruebas", numero=1):
    c = cliente()
    assert c.post("/api/entrar", json={"clave": base.crear_clave(rol, numero)}).status_code == 204
    return c


def responder(c, item="regla-1", valor="si", comentario=""):
    return c.post("/api/respuestas", json={"item": item, "valor": valor, "comentario": comentario})


def test_no_puede_llegar_a_la_base_ni_a_la_bibliografia():
    """La separacion es la garantia principal: solo se admite el detector de datos personales."""
    for ruta in Path(paquete.__file__).parent.glob("*.py"):
        for n in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
            if isinstance(n, ast.ImportFrom) and n.level == 2:
                assert n.module == "privacy.pii", ruta.name
            nombres = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            assert not any(x.split(".")[0] in ("app", "psycopg", "minio") for x in nombres), ruta.name


def test_el_contenido_no_lleva_citas_ni_lo_que_se_esperaba():
    texto = json.dumps(contenido(MD, [], EVALUADOS, REPORTE), ensure_ascii=False)
    assert "cita-privada" not in texto and "secreto" not in texto and "**" not in texto
    assert "Síntoma: rojo" in texto and "Sinequias" in texto and "Pocos datos." in texto


@pytest.mark.parametrize("marca", [None, False, "true"])
def test_un_caso_sin_la_marca_de_inventado_no_se_publica(marca):
    with pytest.raises(ValueError, match="inventado"):
        contenido(MD, [], [EVALUADOS[0] | {"synthetic": marca}], REPORTE)


def test_los_casos_del_proyecto_forman_un_contenido_valido(synthetic_dir, tmp_path):
    casos = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((synthetic_dir / "casos").glob("*.json"))]
    ruta = tmp_path / "c.json"
    ruta.write_text(json.dumps(contenido(MD, casos)), encoding="utf-8")
    assert sum(i.endswith("-creible") for i in leer(ruta).items) == len(casos) > 0


def test_sin_clave_no_se_ve_nada(base):
    c = cliente()
    assert c.get("/api/contenido").status_code == 401 and responder(c).status_code == 401
    assert c.post("/api/entrar", json={"clave": "AAAA-AAAA-AAAA-AAAA-AAAA"}).status_code == 401
    assert "Una" not in c.get("/").text
    for ruta in ("/docs", "/redoc", "/openapi.json", "/contenido.json"):
        assert c.get(ruta).status_code == 404


def test_entra_con_la_clave_y_la_cookie_va_protegida(base):
    clave = base.crear_clave("oftalmologo", 1)
    c = cliente()
    r = c.post("/api/entrar", json={"clave": f" {clave.lower().replace('-', ' ')} "})
    galleta = r.headers["set-cookie"].lower()
    assert r.status_code == 204 and all(x in galleta for x in ("httponly", "secure", "samesite=strict"))
    assert c.get("/api/contenido").json()["revisor"] == "oftalmologo 1"
    assert clave.replace("-", "").encode() not in base.ruta.read_bytes() and clave.encode() not in base.ruta.read_bytes()


def test_sin_https_la_sesion_no_viaja(base):
    c = cliente("http://ejemplo.org")
    c.post("/api/entrar", json={"clave": base.crear_clave("pruebas", 1)})
    assert c.get("/api/contenido").status_code == 401


def test_salir_revocar_y_vencer_cierran_la_sesion(base, monkeypatch):
    c = dentro(base)
    sesion = c.cookies["sesion"]
    c.post("/api/salir", json={})
    assert base.quien(sesion) is None
    c = dentro(base, numero=2)
    assert base.revocar("pruebas", 2) and c.get("/api/contenido").status_code == 401
    c = dentro(base, numero=3)
    ahora = modulo.time.time()
    monkeypatch.setattr(modulo.time, "time", lambda: ahora + modulo.DURACION_SESION + 1)
    assert c.get("/api/contenido").status_code == 401


def test_no_hay_dos_claves_vigentes_para_la_misma_persona(base):
    primera = base.crear_clave("pruebas", 1)
    with pytest.raises(ValueError, match="ya tiene"):
        base.crear_clave("pruebas", 1)
    base.revocar("pruebas", 1)
    assert base.crear_clave("pruebas", 1) != primera and base.entrar(primera) is None


def test_guarda_todo_y_vale_la_ultima_respuesta(base):
    c, otro = dentro(base), dentro(base, numero=2)
    assert responder(c).status_code == 204
    assert responder(c, valor="no", comentario="Falta la edad").status_code == 204
    assert c.get("/api/contenido").json()["respuestas"] == {"regla-1": {"valor": "no", "comentario": "Falta la edad"}}
    assert otro.get("/api/contenido").json()["respuestas"] == {}  # cada uno ve solo lo suyo
    with base._abrir() as con:
        assert con.execute("SELECT count(*) FROM respuestas").fetchone()[0] == 2
    for orden in ("UPDATE respuestas SET valor = 'si'", "DELETE FROM respuestas"):
        with pytest.raises(modulo.sqlite3.IntegrityError), base._abrir() as con:
            con.execute(orden)


@pytest.mark.parametrize(("cuerpo", "estado"), [
    ({"item": "no-existe"}, 422), ({"valor": "quizas"}, 422), ({"item": "ia-a-1-1-1", "valor": "si"}, 422),
    ({"comentario": "Lo vi en el paciente Juan"}, 422), ({"comentario": "x" * 1001}, 422), ({"comentario": "x" * MAX_CUERPO}, 413)])
def test_rechaza_lo_que_no_corresponde(base, cuerpo, estado):
    c = dentro(base)
    assert responder(c, **cuerpo).status_code == estado
    assert c.get("/api/contenido").json()["respuestas"] == {}


def test_si_cambia_el_contenido_no_se_mezclan_las_respuestas(base, carpeta):
    c = dentro(base)
    responder(c)
    ruta = carpeta / "contenido.json"
    ruta.write_text(ruta.read_text(encoding="utf-8").replace("Dolor", "Golpe"), encoding="utf-8")
    nuevo = cliente()
    nuevo.cookies = c.cookies
    assert nuevo.get("/api/contenido").json()["respuestas"] == {}


def test_exporta_cada_respuesta_con_el_texto_corregido(base, carpeta):
    c = dentro(base, "oftalmologo", 1)
    responder(c, "ia-a-1-1-1", "mal")
    responder(c, "regla-1", None, "")  # borrada: no cuenta
    r = exportar(base, leer(carpeta / "contenido.json"))
    assert r["revisores"] == {"oftalmologo 1 (#1)": [
        {"item": "ia-a-1-1-1", "texto": "Síntoma: rojo", "grupo": "Propuesta 1: Uveítis (OD)", "valor": "mal", "comentario": ""}]}


def test_cabeceras_de_seguridad_tambien_en_los_errores(base):
    c = cliente()
    for r in (c.get("/"), c.get("/api/contenido"), c.get("/app.js"), c.get("/estilo.css")):
        assert "default-src 'none'" in r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"
        assert "noindex" in r.headers["x-robots-tag"]


@pytest.mark.parametrize("texto", ['{"partes": []}', '{"sintetico": true, "partes": []}'])
def test_no_arranca_con_un_contenido_dudoso(tmp_path, texto):
    ruta = tmp_path / "c.json"
    ruta.write_text(texto, encoding="utf-8")
    with pytest.raises(RuntimeError):
        leer(ruta)
    with pytest.raises(RuntimeError, match="falta"):
        leer(tmp_path / "otro.json")


# --- Hojas clinicas inventadas ---

PDF = {"content-type": "application/pdf"}


def cargar(c, pdf=b"%PDF-1.4 x", consulta="?inventado=true", tipo=PDF):
    return c.post("/api/hojas" + consulta, content=pdf, headers=tipo)


def bloque(id):
    return {"titulo": "T", "modelo": "m", "caso": {"datos": [], "ojos": []}, "items": [
        {"id": f"ia-{id}-1", "texto": "¿Es razonable?", "opciones": [["si", "Sí"], ["no", "No"]], "comentario": True, "grupo": "Uveítis"}]}


def test_la_hoja_espera_y_su_respuesta_solo_la_ve_quien_la_cargo(base, carpeta):
    c, otro = dentro(base, "oftalmologo", 1), dentro(base, numero=2)
    id = cargar(c).json()["id"]
    assert c.get("/api/hojas").json()[0]["estado"] == "en_cola" and otro.get("/api/hojas").json() == []
    assert base.tomar_hoja() == (id, b"%PDF-1.4 x") and base.tomar_hoja() is None
    base.terminar_hoja(id, "lista", bloque=bloque(id))
    assert responder(otro, f"ia-{id}-1").status_code == 422 and responder(c, f"ia-{id}-1", "quizas").status_code == 422
    assert responder(c, f"ia-{id}-1", "no", "Falta queratitis").status_code == 204
    assert c.get("/api/hojas").json()[0]["respuestas"] == {f"ia-{id}-1": {"valor": "no", "comentario": "Falta queratitis"}}
    r = exportar(base, leer(carpeta / "contenido.json"))
    assert r["revisores"]["oftalmologo 1 (#1)"][0]["grupo"] == "Uveítis" and r["hojas"][0]["id"] == id


def test_el_pdf_se_borra_al_terminar(base):
    c = dentro(base)
    id = cargar(c, b"%PDF-1.4 dato-de-prueba").json()["id"]
    assert b"dato-de-prueba" in base.ruta.read_bytes()
    base.terminar_hoja(id, "rechazada", "No.")
    assert b"dato-de-prueba" not in base.ruta.read_bytes()


@pytest.mark.parametrize(("args", "estado"), [
    ({"consulta": ""}, 422), ({"pdf": b"hola"}, 415), ({"tipo": {"content-type": "text/plain"}}, 415), ({"pdf": b"%PDF-" + b"x" * 2_000_000}, 413)])
def test_no_admite_otra_cosa_que_un_pdf_inventado(base, args, estado):
    c = dentro(base)
    assert cargar(c, **args).status_code == estado and c.get("/api/hojas").json() == []


def test_sin_clave_no_se_cargan_hojas_y_hay_un_limite(base):
    assert cargar(cliente()).status_code == 401 and cliente().get("/hoja-de-ejemplo.pdf").status_code == 401
    c = dentro(base)
    assert c.get("/hoja-de-ejemplo.pdf").content.startswith(b"%PDF-")
    assert [cargar(c).status_code for _ in range(4)] == [201, 201, 201, 429]


def test_una_hoja_que_hace_caer_el_proceso_no_se_reintenta_sin_fin(base):
    c = dentro(base)
    cargar(c)
    for _ in range(modulo.MAX_INTENTOS):
        assert base.tomar_hoja()
        base.retomar_hojas()
    assert base.tomar_hoja() is None and c.get("/api/hojas").json()[0]["estado"] == "fallo"


def test_los_diagnosticos_van_antes_que_los_casos():
    titulos = [p["titulo"] for p in contenido(MD, [], EVALUADOS, REPORTE)["partes"]]
    assert titulos == ["Lo que propuso la inteligencia artificial", "Signos de alarma", "Casos anteriores inventados"]
