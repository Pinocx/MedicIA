"""Imagen agregada desde la pantalla: solo dibujos de la lista, sin guardar nada."""
import hashlib
import io
import os
import re

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.cases import images, router  # noqa: E402
from app.main import app  # noqa: E402
from app.web.router import CARPETA  # noqa: E402

cliente = TestClient(app)


@pytest.fixture(autouse=True)
def casos(monkeypatch, synthetic_dir):
    monkeypatch.setattr(router, "CASOS", synthetic_dir / "casos")
    return synthetic_dir / "casos"


def subir(contenido, ojo="OD", tipo="image/png"):
    return cliente.post(f"/cases/image?ojo={ojo}", content=contenido, headers={"content-type": tipo})


def test_admite_los_dibujos_del_proyecto(casos):
    rutas = sorted((casos / "imagenes").glob("*.png"))
    assert rutas
    for ruta in rutas:
        ojo = ruta.stem[-2:]
        r = subir(ruta.read_bytes(), ojo)
        assert r.status_code == 200, r.text
        assert (r.json()["sha256"], r.json()["ojo"]) == (hashlib.sha256(ruta.read_bytes()).hexdigest(), ojo)
        assert "no se usa" in r.json()["aviso"]


def test_una_imagen_ajena_se_rechaza_sin_abrirla(monkeypatch):
    monkeypatch.setattr(router, "controlar", lambda *_: pytest.fail("no se debe abrir"))
    b = io.BytesIO()
    Image.new("RGB", (600, 600), (120, 60, 30)).save(b, "PNG")
    r = subir(b.getvalue())
    assert r.status_code == 422 and "pacientes no se admiten" in r.json()["detail"]


def test_el_dibujo_del_otro_ojo_se_rechaza(casos):
    r = subir((casos / "imagenes/CASO-SYN-0011-OI.png").read_bytes(), "OD")
    assert r.status_code == 422 and "OI" in r.json()["detail"]


def test_sin_calidad_suficiente_se_rechaza(casos, monkeypatch):
    monkeypatch.setattr(router, "motivo_de_rechazo", lambda *_: "la imagen esta demasiado oscura")
    r = subir((casos / "imagenes/CASO-SYN-0011-OD.png").read_bytes())
    assert r.status_code == 422 and "oscura" in r.json()["detail"]


def test_formato_ojo_y_tamano(casos, monkeypatch):
    dibujo = (casos / "imagenes/CASO-SYN-0011-OD.png").read_bytes()
    assert subir(dibujo, tipo="image/gif").status_code == 415
    assert subir(dibujo, tipo="image/jpeg").status_code == 422  # es un PNG
    assert subir(dibujo, ojo="ambos").status_code == 422
    assert cliente.post("/cases/image", content=dibujo, headers={"content-type": "image/png"}).status_code == 422
    monkeypatch.setattr(images, "MAX_BYTES", 10)
    monkeypatch.setattr(router, "MAX_BYTES_IMAGEN", 10)
    assert subir(dibujo).status_code == 413


def test_la_pantalla_dice_que_la_imagen_no_interviene():
    html = (CARPETA / "index.html").read_text(encoding="utf-8")
    assert "no interviene en la búsqueda ni en los diagnósticos" in re.sub(r"\s+", " ", html)
