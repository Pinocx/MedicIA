"""Registro de modelos de imagen. Los datos estan en registry.json, versionados en Git."""
import json
from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .contract import Modalidad, NivelValidacion, Tarea, TipoSalida, _Estricto

RUTA = Path(__file__).with_name("registry.json")


class Modo(str, Enum):
    COMERCIAL = "comercial"
    INVESTIGACION = "investigacion"


class Licencia(_Estricto):
    estado: Literal["revisada", "sin_revisar", "no_aplica"]
    licencia: str | None = None
    url: str | None = None

    @model_validator(mode="after")
    def _con_origen(self):
        if self.estado == "revisada" and not (self.licencia and self.url):
            raise ValueError("una licencia revisada necesita su nombre y su URL")
        return self


class Licencias(_Estricto):
    codigo: Licencia
    pesos: Licencia
    pesos_ajustados: Licencia
    datos_entrenamiento: Licencia
    datos_evaluacion: Licencia
    dependencias: Licencia


class Capacidad(_Estricto):
    tipo: TipoSalida
    objetivo: str | None = None

    @model_validator(mode="after")
    def _coherente(self):
        if (self.tipo is TipoSalida.CLASIFICACION) != bool(self.objetivo):
            raise ValueError("una clasificacion, y solo ella, declara para que se entreno")
        return self


class Checkpoint(_Estricto):
    ubicacion: str
    sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")


class Ficha(_Estricto):
    id: str = Field(pattern="^[a-z0-9-]+$")
    familia: str
    version: str
    estado: Literal["disponible", "no_integrado", "bloqueado", "descartado"]
    simulado: bool = False
    modalidades: tuple[Modalidad, ...] = Field(min_length=1)
    tareas: tuple[Capacidad, ...] = Field(min_length=1)
    checkpoint: Checkpoint | None
    framework: str
    dependencias: tuple[str, ...]
    hardware: str
    licencias: Licencias
    uso_comercial: Literal["verificado", "sin_verificar", "prohibido"]
    nivel_validacion: NivelValidacion
    notas: str = ""

    @model_validator(mode="after")
    def _coherente(self):
        if self.uso_comercial == "verificado" and any(
                x.estado == "sin_revisar" for x in dict(self.licencias).values()):
            raise ValueError(f"{self.id}: no puede haber uso comercial verificado con licencias sin revisar")
        if self.estado == "disponible" and not self.simulado and not (self.checkpoint and self.checkpoint.sha256):
            raise ValueError(f"{self.id}: un modelo disponible necesita el SHA-256 de sus pesos")
        return self

    def motivo_de_exclusion(self, modalidad: Modalidad, tarea: Tarea, modo: Modo,
                            autorizado: bool = False) -> str | None:
        """'autorizado': el usuario declaro en la configuracion que tiene la autorizacion escrita de los autores."""
        if self.estado != "disponible":
            return f"estado {self.estado}"
        if modo is Modo.COMERCIAL and self.simulado:
            return "es un modelo simulado"
        if modo is Modo.COMERCIAL and self.uso_comercial != "verificado" and not autorizado:
            return "derechos comerciales sin verificar"
        if modalidad not in self.modalidades:
            return f"no admite {modalidad.value}"
        if Capacidad(tipo=tarea.tipo, objetivo=tarea.objetivo) not in self.tareas:
            return "no realiza esa tarea"
        return None


def cargar_registro(ruta: Path = RUTA) -> dict[str, Ficha]:
    fichas = [Ficha.model_validate(x) for x in json.loads(ruta.read_text(encoding="utf-8"))]
    registro = {f.id: f for f in fichas}
    if len(registro) != len(fichas):
        raise ValueError("hay modelos repetidos en el registro")
    return registro
