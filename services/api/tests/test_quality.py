"""Con dibujos sinteticos: ninguna foto de pacientes."""
import io

import pytest
from PIL import Image

from app.tools.evaluate_quality import DANOS
from app.tools.try_vision import dibujar, dibujar_oct
from app.vision.contract import Modalidad
from app.vision.quality import medir, medir_imagen, motivo_de_rechazo, problemas

FONDO, OCT = Modalidad.FONDO_DE_OJO, Modalidad.OCT


def png(img) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def abrir(b):
    return Image.open(io.BytesIO(b)).convert("RGB")


@pytest.mark.parametrize("lesion", [None, "exudados", "hemorragias"])
def test_un_dibujo_nitido_pasa(lesion):
    assert problemas(medir(dibujar(lesion)), FONDO) == []


@pytest.mark.parametrize("dano", DANOS)
def test_avisa_el_problema_que_tiene(dano):
    arruinar, aviso = DANOS[dano]
    assert any(aviso in p for p in problemas(medir(png(arruinar(abrir(dibujar())))), FONDO))


def test_demasiado_chica():
    assert "es demasiado chica" in problemas(medir(png(abrir(dibujar()).resize((300, 300)))), FONDO)


def test_oct():
    assert problemas(medir(dibujar_oct()), OCT) == []
    assert problemas(medir(png(Image.new("L", (600, 400), 60))), OCT) == ["casi no tiene contraste"]
    # Una OCT cargada como fondo de ojo no pasa.
    assert any("no parece" in p for p in problemas(medir(dibujar_oct()), FONDO))


def test_medir_no_modifica_la_imagen():
    img = abrir(dibujar())
    medir_imagen(img, 800)
    assert img.size == (800, 800)


@pytest.mark.parametrize("contenido", [b"", b"%PDF-1.7", dibujar()[:200]])
def test_un_archivo_roto_es_un_error(contenido):
    with pytest.raises(ValueError, match="no se puede leer"):
        medir(contenido)


@pytest.mark.parametrize("dano, bloquea", [("oscura", True), ("sin_color", True), ("borrosa", False), ("clara", False)])
def test_solo_bloquean_las_reglas_aprobadas(dano, bloquea):
    assert bool(motivo_de_rechazo(png(DANOS[dano][0](abrir(dibujar()))), FONDO)) is bloquea
