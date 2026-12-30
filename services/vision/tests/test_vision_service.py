"""Con pesos al azar en el formato de cada modelo publicado. Comprueba el circuito, no la calidad."""
import argparse
import base64
import hashlib
import io
import time

import numpy
import pytest
import timm
import torch
from fastapi.testclient import TestClient
from PIL import Image
from safetensors.torch import save_file
from timm.data.constants import IMAGENET_DEFAULT_MEAN, IMAGENET_DEFAULT_STD
from transformers import BertConfig

from app import main, models

CHICO = {"embed_dim": 32, "depth": 2, "num_heads": 2}
VITS = ["retfound-cfp", "retfound-oct", "visionfm-fundus", "visionfm-oct"]
TODOS = ["flair", *VITS]
VOCABULARIO = "\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "a", "fundus", "photograph", "of", "normal",
                         "glaucoma"]).encode()


def imagen(ancho=300, alto=200, formato="PNG", color=None) -> bytes:
    img = Image.new("RGB", (ancho, alto), color) if color else Image.radial_gradient("L").resize((ancho, alto)).convert("RGB")
    b = io.BytesIO()
    img.save(b, formato)
    return b.getvalue()


def guardar_vit(id, ruta, extra=None):
    clase = models.MODELOS[id]
    estado = timm.create_model(clase.arquitectura, num_classes=0, **clase.opciones | CHICO).state_dict() | (extra or {})
    if id.startswith("retfound"):  # como el MAE publicado: con decodificador y norm, sin fc_norm
        estado = {k: v for k, v in estado.items() if not k.startswith("fc_norm")}
        estado |= {"norm.weight": torch.ones(32), "norm.bias": torch.zeros(32), "mask_token": torch.zeros(1, 1, 8),
                   "decoder_embed.weight": torch.zeros(8, 32)}
        contenido = {"model": estado, "args": argparse.Namespace(lr=1), "epoch": 1}
    else:
        contenido = {"teacher": {f"module.backbone.{k}": v for k, v in estado.items()} | {
            "module.head.mlp.0.weight": torch.zeros(2, 2)}, "args": argparse.Namespace(lr=1), "best": numpy.float64(0.5)}
    torch.save(contenido, ruta)


@pytest.fixture(autouse=True)
def carpeta(tmp_path, monkeypatch):
    torch.manual_seed(0)
    for id in VITS:
        c = models.MODELOS[id]
        monkeypatch.setattr(c, "opciones", c.opciones | CHICO)
        (tmp_path / c.archivo).parent.mkdir(exist_ok=True)
        guardar_vit(id, tmp_path / c.archivo)
    f = models.FLAIR
    monkeypatch.setattr(f, "config", {"vocab_size": 11, "hidden_size": 32, "num_hidden_layers": 3,
                                      "num_attention_heads": 2, "intermediate_size": 32})
    monkeypatch.setattr(f, "lado", 64)
    monkeypatch.setattr(f, "extras", {"flair/vocab.txt": hashlib.sha1(
        b"blob %d\0" % len(VOCABULARIO) + VOCABULARIO).hexdigest()})
    (tmp_path / "flair").mkdir()
    (tmp_path / "flair/vocab.txt").write_bytes(VOCABULARIO)
    red = models._RedFLAIR(BertConfig(**f.config))
    save_file(red.state_dict() | {"text_model.model.embeddings.position_ids": torch.arange(512)[None]},
              tmp_path / f.archivo)
    monkeypatch.setattr(main, "CARPETA", tmp_path)
    yield tmp_path
    main._vaciar()


def pedir(carpeta, modelo, contenido=None, sha=None, **otros):
    ruta = carpeta / models.MODELOS[modelo].archivo
    cuerpo = {"modelo": modelo, "tipo": "caracteristicas", "imagen": base64.b64encode(contenido or imagen()).decode(),
              "checkpoint_sha256": sha or (models.sha256(ruta) if ruta.exists() else "0" * 64)} | otros
    return TestClient(main.app).post("/infer", json=cuerpo)


@pytest.mark.parametrize("modelo", TODOS)
def test_caracteristicas_repetibles_y_dependen_de_la_imagen(carpeta, modelo):
    a, b, c = (pedir(carpeta, modelo, i) for i in (imagen(), imagen(), imagen(color=(200, 30, 10))))
    assert a.status_code == 200, a.text
    v = a.json()["valores"]
    assert len(v) == (512 if modelo == "flair" else 32) and v == b.json()["valores"] != c.json()["valores"]
    assert a.json()["version_preproceso"] == models.MODELOS[modelo].version_preproceso


def test_similitud_es_un_coseno_que_no_depende_de_los_demas_textos(carpeta):
    dos = pedir(carpeta, "flair", tipo="similitud", textos=["normal", "glaucoma of a fundus"]).json()["valores"]
    uno = pedir(carpeta, "flair", tipo="similitud", textos=["Normal"]).json()["valores"]
    assert all(-1 <= x <= 1 for x in dos) and dos[0] == pytest.approx(uno[0], abs=1e-6) and dos[0] != dos[1]


@pytest.mark.parametrize("modelo", VITS)
def test_los_modelos_sin_texto_no_comparan(carpeta, modelo):
    assert pedir(carpeta, modelo, tipo="similitud", textos=["normal"]).status_code == 422


def test_similitud_necesita_textos(carpeta):
    assert pedir(carpeta, "flair", tipo="similitud").status_code == 422
    assert pedir(carpeta, "flair", textos=["normal"]).status_code == 422


# --- Memoria ---

def test_solo_un_modelo_en_memoria_y_no_se_recarga(carpeta, monkeypatch):
    cargas = []
    for m in ("retfound-cfp", "flair"):
        clase = models.MODELOS[m]
        monkeypatch.setattr(clase, "cargar", lambda self, m=m, f=clase.cargar: (cargas.append(m), f(self))[1])
    for m in ("flair", "flair", "retfound-cfp", "flair"):
        assert pedir(carpeta, m).status_code == 200
    assert cargas == ["flair", "retfound-cfp", "flair"] and main._cargado["clave"][0] is models.FLAIR


def test_el_modelo_se_libera_sin_uso(carpeta, monkeypatch):
    monkeypatch.setattr(main, "OCIOSO", 0.05)
    pedir(carpeta, "flair")
    for _ in range(100):
        if not main._cargado:
            break
        time.sleep(0.05)
    assert not main._cargado and pedir(carpeta, "flair").status_code == 200


def test_un_vencimiento_viejo_no_libera_el_modelo_en_uso(carpeta):
    pedir(carpeta, "flair")
    viejo = main._cargado["turno"]
    pedir(carpeta, "flair")
    main._vencer(viejo)
    assert main._cargado


def test_si_los_pesos_cambian_no_usa_los_de_memoria(carpeta):
    pedir(carpeta, "visionfm-oct")
    sha = main._cargado["clave"][1]
    guardar_vit("visionfm-oct", carpeta / models.MODELOS["visionfm-oct"].archivo, {"head.x": torch.ones(3)})
    assert "SHA-256" in pedir(carpeta, "visionfm-oct", sha=sha).text


# --- Pesos ---

@pytest.mark.parametrize("modelo", TODOS)
def test_no_usa_pesos_distintos_de_los_del_registro(carpeta, modelo):
    r = pedir(carpeta, modelo, sha="b" * 64)
    assert r.status_code == 422 and "SHA-256" in r.text


@pytest.mark.parametrize("modelo", TODOS)
def test_informa_que_archivos_faltan(carpeta, modelo):
    archivo = models.MODELOS[modelo].archivo
    (carpeta / archivo).unlink()
    assert pedir(carpeta, modelo).status_code == 409
    estado = TestClient(main.app).get("/models").json()
    assert estado[modelo]["faltan"] == [archivo] and sum(bool(e["faltan"]) for e in estado.values()) == 1


@pytest.mark.parametrize("modelo", VITS)
def test_rechaza_una_carga_parcial(carpeta, modelo):
    guardar_vit(modelo, carpeta / models.MODELOS[modelo].archivo, {"blocks.0.sobra": torch.zeros(1)})
    r = pedir(carpeta, modelo)
    assert r.status_code == 422 and "arquitectura" in r.text


@pytest.mark.parametrize("modelo", VITS)
def test_un_pth_con_codigo_no_se_ejecuta(carpeta, modelo):
    class Malo:
        def __reduce__(self):
            return (open, (str(carpeta / "ejecutado"), "w"))

    torch.save({"model": {}, "x": Malo()}, carpeta / models.MODELOS[modelo].archivo)
    r = pedir(carpeta, modelo)
    assert r.status_code == 422 and "no permitidos" in r.text and not (carpeta / "ejecutado").exists()


def test_flair_comprueba_su_vocabulario(carpeta):
    (carpeta / "flair/vocab.txt").write_bytes(VOCABULARIO + b"\notro")
    assert "vocab.txt" in pedir(carpeta, "flair").text


# --- Imagen y preprocesamiento ---

@pytest.mark.parametrize("contenido", [b"%PDF-1.7", b"\x89PNG\r\n\x1a\nroto", imagen()[:80], imagen(formato="BMP")])
def test_imagen_no_valida(carpeta, contenido):
    r = pedir(carpeta, "flair", contenido)
    assert r.status_code == 422 and "no se puede leer" in r.text


def test_imagen_demasiado_grande(carpeta, monkeypatch):
    monkeypatch.setattr(models, "MAX_PIXELES", 100)
    assert "demasiado grande" in pedir(carpeta, "flair").text


def test_cada_modelo_normaliza_a_su_manera():
    gris = Image.new("RGB", (400, 300), (51, 102, 153))
    crudo = torch.tensor([0.2, 0.4, 0.6])
    for clase, media, desvio in (
            (models.RETFoundFondo, IMAGENET_DEFAULT_MEAN, IMAGENET_DEFAULT_STD),
            (models.VisionFMFondo, models.VisionFMFondo.media, models.VisionFMFondo.desvio),
            (models.VisionFMOCT, models.VisionFMOCT.media, models.VisionFMOCT.desvio)):
        x = clase(None).preparar(gris)
        assert x.shape == (3, 224, 224)
        torch.testing.assert_close(x[:, 0, 0], (crudo - torch.tensor(media)) / torch.tensor(desvio), atol=1e-5, rtol=0)


def test_flair_conserva_la_proporcion_y_rellena_abajo_y_a_la_derecha():
    x = models.FLAIR(None).preparar(Image.new("RGB", (400, 200), (255, 255, 255)))
    assert x.shape == (3, 64, 64) and x[:, :32].min() > 0.99 and x[:, 32:].max() == 0


def test_modelo_desconocido(carpeta):
    r = TestClient(main.app).post("/infer", json={"modelo": "otro", "checkpoint_sha256": "a" * 64,
                                                  "tipo": "caracteristicas", "imagen": ""})
    assert r.status_code == 404
