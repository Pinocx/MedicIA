"""Formato de un caso anterior con diagnostico confirmado (version 1).

Los campos desconocidos se rechazan y los datos que faltan quedan en None:
nunca se deducen.
"""
import hashlib
import json
import re
from enum import Enum
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

SCHEMA_VERSION = 1

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Ojo = Literal["OD", "OI"]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sexo(str, Enum):
    F = "F"
    M = "M"
    OTRO = "otro"
    DESCONOCIDO = "desconocido"


class PorOjoTexto(_Base):
    OD: Texto | None = None
    OI: Texto | None = None


class PresionIntraocular(_Base):
    OD: float | None = Field(default=None, ge=0, le=100)
    OI: float | None = Field(default=None, ge=0, le=100)


class ExcavacionPapilar(_Base):
    OD: float | None = Field(default=None, ge=0, le=1)
    OI: float | None = Field(default=None, ge=0, le=1)


class Examen(_Base):
    agudeza_visual: PorOjoTexto | None = None
    metodo_agudeza_visual: Texto | None = None
    presion_intraocular_mmHg: PresionIntraocular | None = None
    metodo_presion_intraocular: Texto | None = None
    excavacion_papilar: ExcavacionPapilar | None = None
    gonioscopia: Texto | None = None
    segmento_anterior: PorOjoTexto | None = None
    fondo_de_ojo: PorOjoTexto | None = None


class ImagenCaso(_Base):
    archivo: Texto
    modalidad: Literal["fondo_de_ojo", "oct"]
    ojo: Ojo
    dia_relativo: int | None = None  # dias desde la consulta; nunca una fecha real
    calidad: Literal["no_evaluada", "apta", "no_apta"] = "no_evaluada"

    @field_validator("archivo")
    @classmethod
    def ruta_relativa_segura(cls, v: str) -> str:
        path = PurePosixPath(v)
        if "\\" in v or ":" in v or path.is_absolute() or ".." in path.parts:
            raise ValueError("debe ser una ruta relativa con '/' y sin '..'")
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            raise ValueError("solo se admiten imagenes PNG o JPEG")
        return v


class DatosClinicos(_Base):
    """Parte comun a un caso anterior y a una consulta en estudio."""

    edad_rango: str
    sexo: Sexo
    motivo_consulta: Texto
    sintomas: list[Texto] = []
    evolucion: Texto | None = None
    antecedentes: list[Texto] = []
    antecedentes_familiares: list[Texto] = []
    medicacion: list[Texto] = []
    alergias: list[Texto] = []
    examen: Examen
    estudios: list[Texto] = []
    imagenes: list[ImagenCaso] = []

    @field_validator("edad_rango")
    @classmethod
    def rango_de_edad(cls, v: str) -> str:
        if v == "90+":
            return v
        m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", v)
        # Un rango estrecho equivale a dar la edad exacta.
        if not m or int(m[2]) - int(m[1]) < 4:
            raise ValueError("usa un rango de al menos 5 anos, como '60-69', o '90+'")
        return v

    @model_validator(mode="after")
    def imagenes_sin_repetir(self):
        names = [i.archivo for i in self.imagenes]
        if len(names) != len(set(names)):
            raise ValueError("hay imagenes repetidas")
        return self


class CasoConfirmado(DatosClinicos):
    version_esquema: Literal[1]
    id: Annotated[str, StringConstraints(pattern=r"^CASO-SYN-\d{4,}$")]
    synthetic: Literal[True]  # ADR-0002
    diagnostico_confirmado: Texto
    diagnostico_ojo: Literal["OD", "OI", "ambos"]
    forma_confirmacion: Texto
    plan: Texto | None = None
    resultado: Texto | None = None

    @field_validator("synthetic", mode="before")
    @classmethod
    def booleano_estricto(cls, v):
        if v is not True:
            raise ValueError("solo se admiten casos sinteticos (ADR-0002)")
        return v

    def contenido_sha256(self) -> str:
        """Huella del contenido, sin el id, para detectar casos duplicados."""
        body = self.model_dump(mode="json", exclude={"id"})
        raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
