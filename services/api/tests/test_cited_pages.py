"""Pagina original de una cita. Los PDF se dibujan aqui: ninguno es un libro real."""
import hashlib
import io
import uuid

import pytest
from PIL import Image

from app.search import pages, router
from test_search import cliente, db, documento  # noqa: F401


def pdf(*colores) -> bytes:
    b = io.BytesIO()
    hojas = [Image.new("RGB", (300, 400), c) for c in colores]
    hojas[0].save(b, "PDF", save_all=True, append_images=hojas[1:])
    return b.getvalue()


class Minio:
    def __init__(self):
        self.objetos, self.lecturas = {}, 0

    def get_object(self, _, clave):
        self.lecturas += 1
        r = io.BytesIO(self.objetos[clave])
        r.release_conn = lambda: None
        return r


@pytest.fixture
def minio(monkeypatch, tmp_path):
    m = Minio()
    monkeypatch.setattr(pages, "CARPETA", tmp_path / "paginas")
    monkeypatch.setattr(router, "get_client", lambda *_, **__: m)
    return m


@pytest.fixture
def cita(db, minio):  # noqa: F811
    contenido = pdf("red", "blue")
    doc = documento(db, "libro", ["uno", "dos"])
    db.execute("UPDATE ingest.documents SET sha256 = %s, original_object_key = 'libro.pdf' WHERE id = %s",
               (hashlib.sha256(contenido).hexdigest(), doc))
    db.commit()
    minio.objetos["libro.pdf"] = contenido
    return [i for i, in db.execute("SELECT id FROM ingest.chunks ORDER BY ordinal")]


def pedir(cliente, chunk, n):  # noqa: F811
    return cliente.get(f"/bibliography/chunks/{chunk}/pages/{n}")


def test_muestra_la_pagina_citada_y_no_otra(cliente, cita):  # noqa: F811
    r = pedir(cliente, cita[1], 2)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.headers["cache-control"] == "no-store"
    rojo, _, azul = Image.open(io.BytesIO(r.content)).getpixel((200, 200))
    assert azul > 200 and rojo < 60
    assert pedir(cliente, cita[1], 1).status_code == 404
    assert pedir(cliente, uuid.uuid4(), 1).status_code == 404
    assert pedir(cliente, cita[0], 10**12).status_code == 404


def test_no_muestra_un_documento_marcado(cliente, cita, db):  # noqa: F811
    db.execute("UPDATE ingest.documents SET stage = 'normalized', pii_status = 'flagged'")
    db.commit()
    assert pedir(cliente, cita[0], 1).status_code == 404


def test_no_muestra_un_original_alterado(cliente, cita, minio):  # noqa: F811
    minio.objetos["libro.pdf"] += b"x"
    r = pedir(cliente, cita[0], 1)
    assert r.status_code == 500 and "no coincide" in r.text and not list(pages.CARPETA.iterdir())


def test_copia_el_libro_una_vez_y_guarda_pocos(cliente, cita, minio):  # noqa: F811
    pedir(cliente, cita[0], 1)
    pedir(cliente, cita[1], 2)
    assert minio.lecturas == 1
    for i in range(pages.MAX_LIBROS + 2):
        contenido = pdf((i, 0, 0))
        minio.objetos[f"{i}"] = contenido
        pages.dibujar_pagina(minio, "b", f"{i}", hashlib.sha256(contenido).hexdigest(), 1)
    assert len(list(pages.CARPETA.iterdir())) == pages.MAX_LIBROS
