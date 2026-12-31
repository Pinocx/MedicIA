from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .embeddings import es_url_local


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_name: str = "medic-ia-api"
    app_env: str = "dev"
    clinical_data_mode: str = "synthetic"
    bibliography_processing: str = "local"

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "medic_ia"
    postgres_user: str = "medic"
    postgres_password: str

    minio_endpoint: str = "minio:9000"
    minio_root_user: str
    minio_root_password: str
    minio_secure: bool = False
    minio_bucket_originals: str = "originals"
    minio_bucket_normalized: str = "normalized"

    ollama_url: str = "http://host.docker.internal:11434"
    ai_provider: str = "ollama"  # ollama, anthropic u openai
    ai_model: str = "qwen3.8:27b"  # provisional (ADR-0007, D-04)
    # Proveedores externos, de pago (ADR-0012). Hacen falta las tres cosas: encenderlos, una clave y un tope mayor que 0.
    ai_external_enabled: bool = False
    ai_monthly_limit_usd: Decimal = Field(default=Decimal(0), ge=0)
    anthropic_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    # Signos de alarma: borrador sin aprobar (docs/specialties/signos-de-alarma.md).
    alarms_draft: bool = False
    # Diagnosticos por IA en la pantalla: apagados mientras ningun modelo sea apto (ADR-0007, ADR-0010).
    differentials_draft: bool = False
    # Modelos de imagen (ADR-0008): ids de app/vision/registry.json, por orden de preferencia.
    vision_models: str = ""
    vision_mode: Literal["comercial", "investigacion"] = "comercial"
    vision_url: str = "http://vision:8100"  # servicio local sin red externa

    # Autorizacion ESCRITA de los autores para uso comercial: si o no (ADR-0008). Con 'si', sus modelos
    # tambien se habilitan en modo comercial, sin tocar VISION_MODELS. No cambia su nivel de validacion.
    retfound_uso_comercial: bool = False
    visionfm_uso_comercial: bool = False

    @field_validator("retfound_uso_comercial", "visionfm_uso_comercial", "ai_external_enabled", mode="before")
    @classmethod
    def si_o_no(cls, v: object) -> object:
        if isinstance(v, str):
            v = v.strip().lower()
            return {"si": True, "sí": True, "": False}.get(v, v)  # yes, no, true y false ya los entiende pydantic
        return v

    @field_validator("ai_monthly_limit_usd", mode="before")
    @classmethod
    def tope_con_coma(cls, v: object) -> object:
        return (v.strip().replace(",", ".") or "0") if isinstance(v, str) else v

    @field_validator("ollama_url")
    @classmethod
    def ollama_local(cls, v: str) -> str:
        if not es_url_local(v):
            raise ValueError("OLLAMA_URL debe apuntar a este equipo (ADR-0002, ADR-0005).")
        return v

    @field_validator("vision_url")
    @classmethod
    def vision_local(cls, v: str) -> str:
        if not (es_url_local(v) or v.rstrip("/") == "http://vision:8100"):
            raise ValueError("VISION_URL debe apuntar a este equipo (ADR-0002, ADR-0008).")
        return v

    @field_validator("clinical_data_mode")
    @classmethod
    def solo_sinteticos(cls, v: str) -> str:
        if v != "synthetic":
            raise ValueError(
                "CLINICAL_DATA_MODE debe ser 'synthetic'. "
                "Cambiarlo requiere un ADR y revision de privacidad."
            )
        return v

    @field_validator("bibliography_processing")
    @classmethod
    def bibliografia_local(cls, v: str) -> str:
        if v not in {"local", "external_allowed"}:
            raise ValueError("BIBLIOGRAPHY_PROCESSING debe ser 'local' o 'external_allowed'.")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()