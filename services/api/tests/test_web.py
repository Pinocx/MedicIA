import os
import re

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.cases.schema import DatosClinicos, Examen  # noqa: E402
from app.main import app  # noqa: E402
from app.web.router import CARPETA  # noqa: E402

cliente = TestClient(app)
HTML = (CARPETA / "index.html").read_text(encoding="utf-8")
JS = (CARPETA / "app.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("ruta, tipo", [("/ui", "text/html"), ("/ui/app.js", "text/javascript"), ("/ui/estilo.css", "text/css"),
                                        ("/ui/revision", "text/html"), ("/ui/revision.js", "text/javascript")])
def test_sirve_los_archivos_con_politica_de_contenido(ruta, tipo):
    r = cliente.get(ruta)
    assert r.status_code == 200 and r.headers["content-type"].startswith(tipo)
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "unsafe" not in csp and "http" not in csp


def test_no_sirve_otros_archivos():
    assert cliente.get("/ui/router.py").status_code == 404
    assert cliente.get("/ui/..%2frouter.py").status_code == 404


def test_sin_recursos_externos_ni_html_dinamico():
    todo = "".join(p.read_text(encoding="utf-8") for p in CARPETA.iterdir())
    assert not re.search(r"https?://|innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|localStorage|sessionStorage", todo)
    assert not re.search(r"<script(?![^>]*src=)|\son\w+=|style=", HTML + (CARPETA / "revision.html").read_text(encoding="utf-8"))


def test_los_campos_existen_en_el_esquema():
    campos = set(re.findall(r'name="([^"]+)"', HTML)) - {"viewport", "pregunta", "synthetic"}  # las preguntas de alarma se crean con app.js
    validos = set(DatosClinicos.model_fields) | set(Examen.model_fields)
    assert {c.split(".")[0] for c in campos} <= validos
    for rango in re.findall(r"<option>([^<]+)</option>", HTML):
        DatosClinicos(edad_rango=rango, sexo="F", motivo_consulta="x", examen={})


def test_dice_sus_limites():
    for texto in ("No usar con pacientes", "Parecido no es probabilidad", "ningún modelo evaluado es confiable"):
        assert texto in HTML
    assert "no se revisó en busca de urgencias" in JS and "no descarta una urgencia" in JS


def test_los_diagnosticos_por_ia_estan_apagados_por_defecto():
    assert cliente.get("/assistant/differentials/status").json() ["en_pantalla"] is False
    assert re.search(r'<div id="ia-panel" hidden>', HTML) and 'id="historial-seccion" hidden' in HTML and "ningún modelo evaluado es confiable" in JS
    assert "if (!ia || !ia.en_pantalla) return;" in JS


def test_la_revision_no_trae_ninguna_decision_elegida():
    assert "let elegida = null" in JS and "Falta tu decisión" in JS


def test_primero_el_diagnostico_despues_los_casos_y_al_final_la_bibliografia():
    orden = [HTML.index(x) for x in ('id="alarmas"', 'id="ia-panel"', 'id="casos"', 'id="biblio"')]
    assert orden == sorted(orden)
    assert JS.index('"Casos que señaló la IA"') < JS.index('"Bibliografía sobre cada diagnóstico"')
