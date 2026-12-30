"""Formato que se exige al modelo (MIA-16).

Solo puede senalar datos, casos y fragmentos que se le enviaron: las etiquetas validas
forman parte del esquema, asi que una cita inventada invalida la respuesta entera.
Desde la version 3 no redacta por que un dato apoya un diagnostico: ahi atribuia hallazgos que no constan.
"""
import re
from collections.abc import Collection
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, create_model, model_validator

NO_CONSTA = "NO_CONSTA"  # solo en las propuestas guardadas de las versiones 1 y 2
_PROBABILIDAD = re.compile(r"\d\s*(%|por ciento).{0,40}\b(probab|riesgo|certeza|confianza)|"
                           r"\b(probab|riesgo|certeza|confianza)\w*.{0,40}\d\s*(%|por ciento)", re.I)
_ETIQUETA = re.compile(r"\b[DCF]\d+\b")


def _texto(maximo: int, etiquetas: Collection[str]):
    def revisar(v: str) -> str:
        if _PROBABILIDAD.search(v):
            raise ValueError("no se admiten probabilidades: el sistema no las calcula")
        if not set(_ETIQUETA.findall(v)) <= set(etiquetas):
            raise ValueError("el texto menciona un dato, caso o fragmento que no se envio")
        return v

    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=maximo),
                     AfterValidator(revisar)]


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RespuestaBase(_Estricto):
    estado: Literal["borrador", "abstencion"]

    @model_validator(mode="after")
    def _coherente(self):
        if self.estado == "abstencion":
            if self.hipotesis or not self.motivo_abstencion:
                raise ValueError("una abstencion lleva motivo y ninguna hipotesis")
        elif len(self.hipotesis) < 2:  # RF-16: nunca una sola, que se leeria como definitiva
            raise ValueError("un borrador lleva al menos dos hipotesis")
        claves = [(h.diagnostico.casefold(), h.ojo) for h in self.hipotesis]
        if len(set(claves)) != len(claves):
            raise ValueError("hay hipotesis repetidas")
        return self


def _lista_de(etiquetas: list[str], maximo: int):
    if not etiquetas:
        return Annotated[list[str], Field(max_length=0)]
    return Annotated[list[Literal[tuple(etiquetas)]], Field(max_length=maximo)]


def crear_formato(datos: list[str], casos: list[str], fragmentos: list[str]) -> type[RespuestaBase]:
    def texto(maximo: int):
        return _texto(maximo, [*datos, *casos, *fragmentos])

    hipotesis = create_model(
        "Hipotesis", __base__=_Estricto,
        diagnostico=(texto(120), ...),
        ojo=(Literal["OD", "OI", "ambos"], ...),
        a_favor=(Annotated[list[Literal[tuple(datos)]], Field(min_length=1, max_length=5)], ...),
        en_contra=(_lista_de(datos, 4), ...),
        # Obligatorio: nunca una hipotesis sin nada que la ponga en duda.
        esperable_que_no_consta=(Annotated[list[texto(120)], Field(min_length=1, max_length=2)], ...),
        casos_similares=(_lista_de(casos, 3), ...),
        citas=(_lista_de(fragmentos, 3), ...))
    return create_model(
        "Respuesta", __base__=RespuestaBase,
        motivo_abstencion=(texto(300) | None, ...),
        hipotesis=(Annotated[list[hipotesis], Field(max_length=4)], ...),
        datos_faltantes=(Annotated[list[texto(200)], Field(max_length=5)], ...),
        limitaciones=(Annotated[list[texto(200)], Field(max_length=4)], ...))
