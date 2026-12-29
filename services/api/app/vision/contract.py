"""Contrato comun de los modelos de imagen (MIA-23, ADR-0008).

Caracteristicas, similitud y clasificacion son tipos distintos a proposito: nada los
convierte entre si, y ninguno es un diagnostico.
"""
import hashlib
import uuid
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..gateway.policy import TipoDato


class Modalidad(str, Enum):
    FONDO_DE_OJO = "fondo_de_ojo"
    OCT = "oct"


class TipoSalida(str, Enum):
    CARACTERISTICAS = "caracteristicas"
    SIMILITUD = "similitud"
    CLASIFICACION = "clasificacion"


class NivelValidacion(str, Enum):
    """La conclusion revisada por el medico no esta aqui: ningun modelo puede asignarla."""
    INVESTIGACION = "investigacion"
    EXPERIMENTAL = "experimental"
    VALIDADO_TECNICAMENTE = "validado_tecnicamente"
    VALIDADO_CLINICAMENTE = "validado_clinicamente"


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


@dataclass(frozen=True)
class Imagen:
    contenido: bytes
    modalidad: Modalidad
    ojo: Literal["OD", "OI"]
    tipo_dato: TipoDato

    @cached_property
    def sha256(self) -> str:
        return hashlib.sha256(self.contenido).hexdigest()


class Tarea(_Estricto):
    tipo: TipoSalida
    objetivo: str | None = None  # que clasifica; solo para clasificacion
    textos: tuple[str, ...] = ()  # con que se compara; solo para similitud

    @model_validator(mode="after")
    def _coherente(self):
        if (self.tipo is TipoSalida.CLASIFICACION) != bool(self.objetivo):
            raise ValueError("el objetivo es obligatorio en una clasificacion y solo en ella")
        if (self.tipo is TipoSalida.SIMILITUD) != bool(self.textos):
            raise ValueError("los textos son obligatorios en una similitud y solo en ella")
        if len(set(self.textos)) != len(self.textos) or not all(t.strip() for t in self.textos):
            raise ValueError("los textos no pueden estar vacios ni repetidos")
        return self


# --- Lo que devuelve un adaptador ---

class Vector(_Estricto):
    valores: tuple[float, ...] = Field(min_length=1)


class Parecido(_Estricto):
    texto: str
    coseno: float = Field(ge=-1, le=1)


class Similitud(_Estricto):
    tipo: Literal["similitud"] = "similitud"
    valores: tuple[Parecido, ...] = Field(min_length=1)


class Clase(_Estricto):
    nombre: str = Field(min_length=1)
    probabilidad: float = Field(ge=0, le=1)


class Clasificacion(_Estricto):
    tipo: Literal["clasificacion"] = "clasificacion"
    objetivo: str
    calibrada: bool
    clases: tuple[Clase, ...] = Field(min_length=2)


# --- Lo que recibe el resto del sistema ---

class Caracteristicas(_Estricto):
    """Referencia al vector guardado; los numeros no se exponen porque no significan nada solos."""
    tipo: Literal["caracteristicas"] = "caracteristicas"
    referencia: str
    dimension: int = Field(gt=0)


Salida = Annotated[Caracteristicas | Similitud | Clasificacion, Field(discriminator="tipo")]


class ResultadoImagen(_Estricto):
    run_id: uuid.UUID
    modelo: str
    version: str
    checkpoint_sha256: str | None
    modalidad: Modalidad
    ojo: Literal["OD", "OI"]
    tarea: Tarea
    estado: Literal["completada", "fallida"]
    salida: Salida | None = None
    motivo: str | None = None
    nivel_validacion: NivelValidacion
    avisos: tuple[str, ...]
    duracion_ms: int
    reutilizado: bool = False

    @model_validator(mode="after")
    def _coherente(self):
        if (self.estado == "completada") != (self.salida is not None):
            raise ValueError("solo un resultado completado tiene salida")
        if (self.estado == "fallida") != bool(self.motivo):
            raise ValueError("solo un resultado fallido tiene motivo")
        return self
