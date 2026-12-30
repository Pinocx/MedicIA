"""Control, carga y consulta de imagenes de casos (MIA-14). Todas son dibujos."""
import hashlib
import io
import json
import os
import shutil
import struct
import zlib

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin  # noqa: E402

from app.cases import images, router  # noqa: E402
from app.cases.images import ImagenRechazada, controlar, leer_imagenes  # noqa: E402
from app.cases.load import cargar, crear_subida, leer_caso  # noqa: E402
from app.cases.similar import datos_clinicos  # noqa: E402
from app.db import conexion  # noqa: E402
from app.main import app  # noqa: E402
from app.migrate import apply_migrations  # noqa: E402


def dibujo(formato="PNG", lado=300, color=(120, 60, 30), **opciones) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (lado, lado), color).save(b, formato, **opciones)
    return b.getvalue()


def con_texto_png() -> bytes:
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", "Juan Ejemplo")
    return dibujo(pnginfo=info)


def con_bloque_privado() -> bytes:
    b, cuerpo = dibujo(), b"prVt" + b"Juan Ejemplo"
    return b[:-12] + struct.pack(">I", 12) + cuerpo + struct.pack(">I", zlib.crc32(cuerpo)) + b[-12:]


def con_exif() -> bytes:
    exif = Image.Exif()
    exif[0x010E] = "Juan Ejemplo"
    return dibujo("JPEG", exif=exif)


def rotulada() -> bytes:
    img = Image.new("RGB", (900, 400), "black")
    ImageDraw.Draw(img).text((60, 120), "JUAN EJEMPLO", fill="white", font=ImageFont.load_default(90))
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def test_admite_png_y_jpeg_limpios():
    assert controlar(dibujo(), ".png") == "image/png"
    assert controlar(dibujo("JPEG"), ".JPG") == "image/jpeg"


@pytest.mark.parametrize("crear, extension, motivo", [
    (lambda: b"", ".png", "tamano"), (lambda: b"no es una imagen", ".png", "valida"),
    (lambda: dibujo("JPEG"), ".png", "valida"), (lambda: dibujo()[:-200], ".png", "valida|agregados"),
    (lambda: dibujo(lado=100), ".png", "lado"), (con_texto_png, ".png", "metadatos"),
    (con_bloque_privado, ".png", "metadatos"), (con_exif, ".jpg", "metadatos"),
    (lambda: dibujo("JPEG", comment=b"Juan"), ".jpg", "metadatos"),
    (lambda: dibujo() + b"extra", ".png", "agregados"), (lambda: dibujo("JPEG") + b"extra", ".jpg", "agregados"),
    (rotulada, ".png", "texto visible")])
def test_rechaza(crear, extension, motivo):
    with pytest.raises(ImagenRechazada, match=motivo) as exc:
        controlar(crear(), extension)
    assert "Juan" not in str(exc.value)


def test_si_falla_el_ocr_se_rechaza(monkeypatch):
    monkeypatch.setattr(images.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 1})())
    with pytest.raises(ImagenRechazada, match="comprobar"):
        controlar(dibujo(), ".png")


@pytest.fixture
def carpeta(tmp_path, synthetic_dir):
    """Copia del caso 11, con sus dos dibujos y la lista de sumas."""
    shutil.copy(synthetic_dir / "casos/CASO-SYN-0011.json", tmp_path)
    shutil.copytree(synthetic_dir / "casos/imagenes", tmp_path / "imagenes")
    return tmp_path


def cambiar(carpeta, imagenes):
    path = carpeta / "CASO-SYN-0011.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | {"imagenes": imagenes}), encoding="utf-8")
    return path


def entrada(archivo, ojo="OD"):
    return {"archivo": archivo, "modalidad": "fondo_de_ojo", "ojo": ojo}


def test_solo_admite_las_de_la_lista(carpeta):
    caso = leer_caso(carpeta / "CASO-SYN-0011.json")
    assert [i.dato.ojo for i in leer_imagenes(caso, carpeta)] == ["OD", "OI"]
    (carpeta / "imagenes/CASO-SYN-0011-OI.png").write_bytes(dibujo())  # valida, pero de origen desconocido
    with pytest.raises(ImagenRechazada, match="imagen 2: no figura en la lista"):
        leer_imagenes(caso, carpeta)
    (carpeta / "imagenes/SHA256SUMS").unlink()
    with pytest.raises(ImagenRechazada, match="imagen 1: no figura"):
        leer_imagenes(caso, carpeta)


def test_rechaza_repetidas_y_ausentes(carpeta):
    shutil.copy(carpeta / "imagenes/CASO-SYN-0011-OD.png", carpeta / "imagenes/copia.png")
    caso = leer_caso(cambiar(carpeta, [entrada("imagenes/CASO-SYN-0011-OD.png"), entrada("imagenes/copia.png", "OI")]))
    with pytest.raises(ImagenRechazada, match="igual a otra"):
        leer_imagenes(caso, carpeta)
    with pytest.raises(ImagenRechazada, match="no se encuentra"):
        leer_imagenes(leer_caso(cambiar(carpeta, [entrada("imagenes/no.png")])), carpeta)


def test_la_lista_coincide_con_los_dibujos_del_repositorio(synthetic_dir):
    carpeta = synthetic_dir / "casos/imagenes"
    lista = dict(reversed(x.split("  ")) for x in (carpeta / "SHA256SUMS").read_text().splitlines())
    assert lista == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in carpeta.glob("*.png")}


# --- Base, almacenamiento y API ---

class Minio:
    def __init__(self, alterar=False):
        self.objetos, self.alterar = {}, alterar

    def put_object(self, bucket, clave, datos, largo, content_type):
        b = datos.read()
        assert len(b) == largo and bucket == "originals"
        self.objetos[clave] = b + b"x" if self.alterar else b

    def get_object(self, bucket, clave):
        r = io.BytesIO(self.objetos[clave])
        r.release_conn = lambda: None
        return r


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def filas(db):
    return db.execute("SELECT eye, modality, media_type, object_key, sha256, quality FROM clinical.case_images "
                      "ORDER BY eye").fetchall()


def test_guarda_el_original_identico_y_sus_datos(db, carpeta):
    minio = Minio()
    assert cargar(db, carpeta, subir=crear_subida(minio, "originals"))["nuevo"] == 1
    r = filas(db)
    assert [x[:3] for x in r] == [(o, "fondo_de_ojo", "image/png") for o in ("OD", "OI")]
    for ojo, _, _, clave, sha, calidad in r:
        original = (carpeta / f"imagenes/CASO-SYN-0011-{ojo}.png").read_bytes()
        assert minio.objetos[clave] == original and hashlib.sha256(original).hexdigest() == sha
        assert calidad == "no_evaluada"


def test_si_el_almacenamiento_altera_la_imagen_no_se_guarda_el_caso(db, carpeta):
    with pytest.raises(RuntimeError, match="no coincide"):
        cargar(db, carpeta, subir=crear_subida(Minio(alterar=True), "originals"))
    assert db.execute("SELECT count(*) FROM clinical.cases").fetchone() == (0,)


def test_dry_run_no_guarda_y_sin_almacenamiento_falla(db, carpeta):
    assert cargar(db, carpeta, dry_run=True)["nuevo"] == 1 and filas(db) == []
    with pytest.raises(RuntimeError, match="almacenamiento"):
        cargar(db, carpeta)


def test_cambiar_las_imagenes_exige_update_y_conserva_el_original(db, carpeta):
    minio = Minio()
    subir = crear_subida(minio, "originals")
    cargar(db, carpeta, subir=subir)
    cambiar(carpeta, [entrada("imagenes/CASO-SYN-0011-OD.png")])
    assert cargar(db, carpeta, subir=subir)["rechazado"] == 1 and len(filas(db)) == 2
    assert cargar(db, carpeta, update=True, subir=subir)["actualizado"] == 1
    assert [f[0] for f in filas(db)] == ["OD"] and len(minio.objetos) == 2


def test_las_imagenes_no_cuentan_al_comparar(synthetic_dir):
    caso = json.loads((synthetic_dir / "casos/CASO-SYN-0011.json").read_text(encoding="utf-8"))
    assert caso["imagenes"] and datos_clinicos(caso) == datos_clinicos(caso | {"imagenes": []})


def test_api_devuelve_solo_lo_registrado_y_verificado(db, carpeta, monkeypatch):
    minio = Minio()
    cargar(db, carpeta, subir=crear_subida(minio, "originals"))
    monkeypatch.setattr(router, "get_client", lambda s: minio)
    app.dependency_overrides[conexion] = lambda: db
    try:
        cliente = TestClient(app)
        _, _, _, clave, sha, _ = filas(db)[0]
        r = cliente.get(f"/cases/CASO-SYN-0011/images/{sha}")
        assert r.status_code == 200 and r.content == minio.objetos[clave]
        assert r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
        assert cliente.get(f"/cases/CASO-SYN-0012/images/{sha}").status_code == 404
        assert cliente.get(f"/cases/CASO-SYN-0011/images/{'0' * 64}").status_code == 404
        assert cliente.get("/cases/CASO-SYN-0011/images/x").status_code == 422
        minio.objetos[clave] += b"x"
        assert cliente.get(f"/cases/CASO-SYN-0011/images/{sha}").status_code == 500
    finally:
        app.dependency_overrides.clear()
