"""Modelos de retina ya entrenados (MIA-24 y MIA-26, ADR-0008).

Cada clase reproduce la carga y el preprocesamiento publicados por sus autores, con
arquitecturas de timm, torchvision y transformers. Nada se descarga: los pesos se leen de
una carpeta local y deben coincidir por completo con la arquitectura.
"""
import argparse
import hashlib
import io
import pickle
from functools import lru_cache
from pathlib import Path

import numpy
import timm
import torch
import torchvision
from PIL import Image
from safetensors.torch import load_file
from timm.data.constants import IMAGENET_DEFAULT_MEAN, IMAGENET_DEFAULT_STD
from tokenizers import BertWordPieceTokenizer
from torchvision.transforms import v2
from transformers import BertConfig, BertModel

MAX_PIXELES = 50_000_000


class ErrorModelo(RuntimeError):
    """Su texto llega a la API: no debe incluir contenido clinico."""


def abrir_imagen(contenido: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(contenido), formats=("PNG", "JPEG"))
        if img.width * img.height > MAX_PIXELES:
            raise ErrorModelo("la imagen es demasiado grande")
        return img.convert("RGB")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ErrorModelo("la imagen no se puede leer") from exc


@lru_cache(maxsize=16)
def _sha256(ruta: str, _tamano: int, _fecha: int) -> str:
    with open(ruta, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def sha256(ruta: Path) -> str:
    """Se recalcula solo si el archivo cambia: algunos pesan 4 GB."""
    e = ruta.stat()
    return _sha256(str(ruta), e.st_size, e.st_mtime_ns)


# Lo unico, aparte de tensores, que traen los archivos de los autores: sus argumentos y, en VisionFM, un
# numero de NumPy, con el nombre de NumPy 1 o 2. No se agregan otros sin revisar que hacen.
_PERMITIDOS = [argparse.Namespace, numpy.dtype, type(numpy.dtype("float64")), numpy._core.multiarray.scalar,
               (numpy._core.multiarray.scalar, "numpy.core.multiarray.scalar")]


def _leer_pth(ruta: Path) -> dict:
    # weights_only impide ejecutar codigo del archivo.
    try:
        with torch.serialization.safe_globals(_PERMITIDOS):
            return torch.load(ruta, map_location="cpu", weights_only=True, mmap=True)
    except pickle.UnpicklingError as exc:
        raise ErrorModelo("el archivo de pesos contiene elementos no permitidos") from exc


def _cargar_exacto(modelo: torch.nn.Module, estado: dict, faltan: set[str] = frozenset(),
                   sobran: tuple[str, ...] = ()) -> None:
    """Como strict=True, salvo las diferencias que se declaran. Una carga parcial daria numeros sin sentido."""
    estado = {k: v for k, v in estado.items() if not k.startswith(sobran)} if sobran else estado
    try:
        r = modelo.load_state_dict(estado, strict=False)
    except RuntimeError as exc:
        raise ErrorModelo("los pesos no coinciden con la arquitectura") from exc
    if set(r.missing_keys) != set(faltan) or r.unexpected_keys:
        raise ErrorModelo("los pesos no coinciden con la arquitectura")


class Modelo:
    archivo: str
    extras: dict[str, str] = {}  # archivo -> identificador de Git
    version_preproceso: str
    tareas = ("caracteristicas",)

    def __init__(self, carpeta: Path):
        self.carpeta = carpeta

    @classmethod
    def faltan(cls, carpeta: Path) -> list[str]:
        return [a for a in (cls.archivo, *cls.extras) if not (carpeta / a).is_file()]

    def cargar(self) -> None:
        raise NotImplementedError

    def caracteristicas(self, img: Image.Image) -> list[float]:
        raise NotImplementedError

    def similitud(self, img: Image.Image, textos: list[str]) -> list[float]:
        raise ErrorModelo("este modelo no compara con textos")


class _ViT(Modelo):
    arquitectura: str
    opciones: dict = {}

    def cargar(self) -> None:
        self.red = timm.create_model(self.arquitectura, pretrained=False, num_classes=0, **self.opciones)
        self._poner_pesos(_leer_pth(self.carpeta / self.archivo))
        self.red.eval()

    def _poner_pesos(self, contenido: dict) -> None:
        raise NotImplementedError

    def preparar(self, img: Image.Image) -> torch.Tensor:
        raise NotImplementedError

    @torch.inference_mode()
    def caracteristicas(self, img: Image.Image) -> list[float]:
        return self.red(self.preparar(img)[None])[0].tolist()


class RETFound(_ViT):
    """ViT-L/16 MAE. Vector: promedio de los parches, como en el codigo de ajuste de los autores.

    El checkpoint de preentrenamiento no trae la normalizacion final del promedio (fc_norm): los
    autores la aprenden al ajustar. Aqui queda en su valor inicial, que no introduce azar.
    """
    arquitectura = "vit_large_patch16_224"
    opciones = {"global_pool": "avg"}
    version_preproceso = "retfound-1"

    def _poner_pesos(self, contenido: dict) -> None:
        if not isinstance(contenido.get("model"), dict):
            raise ErrorModelo("el archivo no tiene el formato de RETFound MAE")
        _cargar_exacto(self.red, contenido["model"], faltan={"fc_norm.weight", "fc_norm.bias"},
                       sobran=("decoder_", "mask_token", "norm."))

    def preparar(self, img: Image.Image) -> torch.Tensor:
        return v2.Compose([
            v2.Resize(256, interpolation=v2.InterpolationMode.BICUBIC), v2.CenterCrop(224), v2.ToImage(),
            v2.ToDtype(torch.float32, scale=True), v2.Normalize(IMAGENET_DEFAULT_MEAN, IMAGENET_DEFAULT_STD)])(img)


class RETFoundFondo(RETFound):
    archivo = "retfound/RETFound_mae_natureCFP.pth"


class RETFoundOCT(RETFound):
    archivo = "retfound/RETFound_mae_natureOCT.pth"


class VisionFM(_ViT):
    """ViT-B/16. Vector: token CLS de la ultima capa. Un codificador y una normalizacion por modalidad."""
    arquitectura = "vit_base_patch16_224"
    opciones = {"global_pool": "token"}
    version_preproceso = "visionfm-1"
    media: tuple[float, ...]
    desvio: tuple[float, ...]

    def _poner_pesos(self, contenido: dict) -> None:
        estado = contenido.get("teacher", contenido)
        if not isinstance(estado, dict):
            raise ErrorModelo("el archivo no tiene el formato de VisionFM")
        estado = {k.replace("module.", "").replace("backbone.", ""): v for k, v in estado.items()}
        _cargar_exacto(self.red, estado, sobran=("head.", "masked_embed"))

    def preparar(self, img: Image.Image) -> torch.Tensor:
        return v2.Compose([
            v2.Resize((224, 224), interpolation=v2.InterpolationMode.BILINEAR), v2.ToImage(),
            v2.ToDtype(torch.float32, scale=True), v2.Normalize(self.media, self.desvio)])(img)


class VisionFMFondo(VisionFM):
    archivo = "visionfm/VFM_Fundus_weights.pth"
    media = (0.423737496137619, 0.2609460651874542, 0.128403902053833)
    desvio = (0.29482534527778625, 0.20167365670204163, 0.13668020069599152)


class VisionFMOCT(VisionFM):
    archivo = "visionfm/VFM_OCT_weights.pth"
    media = (0.21091926, 0.21091926, 0.21091919)
    desvio = (0.17598894, 0.17598891, 0.17598893)


def _unitario(x: torch.Tensor) -> torch.Tensor:
    return x / x.norm(dim=-1, keepdim=True)


class _Proyeccion(torch.nn.Module):
    def __init__(self, entrada: int):
        super().__init__()
        self.projection = torch.nn.Linear(entrada, 512, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return _unitario(self.projection(_unitario(x)))


class _RedFLAIR(torch.nn.Module):
    """Con los mismos nombres que el checkpoint publicado."""

    def __init__(self, config: BertConfig):
        super().__init__()
        self.logit_scale = torch.nn.Parameter(torch.zeros(()))
        self.vision_model = torch.nn.Module()
        self.vision_model.model = torchvision.models.resnet50(weights=None)
        self.vision_model.model.fc = torch.nn.Identity()
        self.vision_model.projection_head_vision = _Proyeccion(2048)
        self.text_model = torch.nn.Module()
        self.text_model.model = BertModel(config)
        self.text_model.projection_head_text = _Proyeccion(config.hidden_size)

    def imagen(self, x: torch.Tensor) -> torch.Tensor:
        return self.vision_model.projection_head_vision(self.vision_model.model(x))

    def texto(self, ids: torch.Tensor, mascara: torch.Tensor) -> torch.Tensor:
        capas = self.text_model.model(input_ids=ids, attention_mask=mascara, output_hidden_states=True).hidden_states
        # Igual que FLAIR: promedia tambien el relleno, asi que cada texto se procesa solo y no lo lleva.
        return self.text_model.projection_head_text(torch.stack([capas[1], capas[2], capas[-1]]).mean(2).mean(0))


class FLAIR(Modelo):
    """ResNet-50 y Bio_ClinicalBERT. El coseno es un parecido con el texto, no una probabilidad."""
    archivo = "flair/model.safetensors"
    # Bio_ClinicalBERT, revision d5892b3. Se comprueba con el identificador de Git que publica el sitio.
    extras = {"flair/vocab.txt": "2ea941cc79a6f3d7985ca6991ef4f67dad62af04"}
    version_preproceso = "flair-1"
    tareas = ("caracteristicas", "similitud")
    frase = "A fundus photograph of {}"
    lado = 512
    config = {"vocab_size": 28996}  # el resto son los valores de BERT base

    def cargar(self) -> None:
        vocabulario = self.carpeta / "flair/vocab.txt"
        datos = vocabulario.read_bytes()
        git = hashlib.sha1(b"blob %d\0" % len(datos) + datos, usedforsecurity=False).hexdigest()
        if git != self.extras["flair/vocab.txt"]:
            raise ErrorModelo("vocab.txt no es la version esperada")
        # En minusculas aunque el vocabulario las distinga: asi lo carga el codigo de FLAIR.
        self.tokenizador = BertWordPieceTokenizer(str(vocabulario), lowercase=True)
        self.tokenizador.enable_truncation(77)
        self.red = _RedFLAIR(BertConfig(**self.config))
        try:
            estado = load_file(self.carpeta / self.archivo)
        except Exception as exc:
            raise ErrorModelo("el archivo no tiene el formato de FLAIR") from exc
        _cargar_exacto(self.red, estado, sobran=("text_model.model.embeddings.position_ids",))
        self.red.eval()

    def preparar(self, img: Image.Image) -> torch.Tensor:
        x = v2.functional.pil_to_tensor(img).to(torch.float32) / 255
        escala = max(x.shape[-2:]) / self.lado
        alto, ancho = (max(1, int(n / escala)) for n in x.shape[-2:])
        x = v2.functional.resize(x, [alto, ancho], antialias=True)
        return torch.nn.functional.pad(x, (0, self.lado - ancho, 0, self.lado - alto))

    @torch.inference_mode()
    def caracteristicas(self, img: Image.Image) -> list[float]:
        return self.red.imagen(self.preparar(img)[None])[0].tolist()

    @torch.inference_mode()
    def similitud(self, img: Image.Image, textos: list[str]) -> list[float]:
        v = self.red.imagen(self.preparar(img)[None])[0]
        cosenos = []
        for texto in textos:
            t = self.tokenizador.encode(self.frase.format(texto))
            cosenos.append(float(v @ self.red.texto(torch.tensor([t.ids]), torch.tensor([t.attention_mask]))[0]))
        return [min(1.0, max(-1.0, c)) for c in cosenos]


MODELOS: dict[str, type[Modelo]] = {
    "flair": FLAIR, "retfound-cfp": RETFoundFondo, "retfound-oct": RETFoundOCT,
    "visionfm-fundus": VisionFMFondo, "visionfm-oct": VisionFMOCT,
}
