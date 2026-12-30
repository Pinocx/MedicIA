"""Vectores de los casos y busqueda de casos anteriores similares (MIA-11).

Uso (dentro del contenedor, con Ollama abierto):
    python -m app.cases.similar   # crea los vectores que falten o hayan cambiado
"""
from dataclasses import dataclass, field, replace

import psycopg

from ..config import get_settings
from ..db import get_conn
from ..embeddings import MODELO, a_pgvector, comprobar_modelo, embed_fragmentos
from .compare import UMBRAL, Comparacion, comparar, puntuar, texto_clinico
from .schema import DatosClinicos

LOTE = 16
_CON_VECTOR = ("clinical.cases c LEFT JOIN clinical.case_embeddings e ON e.case_id = c.id "
               "AND e.model_digest = %(digest)s AND e.content_sha256 = c.content_sha256")


@dataclass(frozen=True)
class ImagenGuardada:
    sha256: str
    modalidad: str
    ojo: str
    calidad: str
    dia_relativo: int | None


@dataclass(frozen=True)
class CasoSimilar:
    caso_id: str
    diagnostico_confirmado: str
    diagnostico_ojo: str
    forma_confirmacion: str
    comparacion: Comparacion
    imagenes: list[ImagenGuardada] = field(default_factory=list)  # solo para verlas: no influyen en el parecido


@dataclass(frozen=True)
class Busqueda:
    casos: list[CasoSimilar]
    consultados: int
    sin_vector: int


def datos_clinicos(data: dict) -> DatosClinicos:
    """Solo la parte comun: deja fuera diagnostico, plan, resultado e imagenes, que no se comparan."""
    return DatosClinicos(**{k: v for k, v in data.items() if k in DatosClinicos.model_fields and k != "imagenes"})


def crear_vectores(conn: psycopg.Connection, url: str, digest: str) -> int:
    filas = conn.execute(f"SELECT c.id, c.content_sha256, c.data FROM {_CON_VECTOR} "
                         "WHERE e.case_id IS NULL AND c.pii_status = 'clean' ORDER BY c.external_id",
                         {"digest": digest}).fetchall()
    conn.commit()  # sin transaccion abierta mientras trabaja el modelo
    for i in range(0, len(filas), LOTE):
        lote = filas[i:i + LOTE]
        vectores = embed_fragmentos(url, [texto_clinico(datos_clinicos(d)) for *_, d in lote])
        with conn.transaction():
            for (caso, sha, _), v in zip(lote, vectores):
                conn.execute(
                    "INSERT INTO clinical.case_embeddings (case_id, model, model_digest, content_sha256, embedding) "
                    "SELECT id, %s, %s, %s, %s::vector FROM clinical.cases WHERE id = %s "
                    "ON CONFLICT (case_id) DO UPDATE SET model = EXCLUDED.model, model_digest = EXCLUDED.model_digest, "
                    "content_sha256 = EXCLUDED.content_sha256, embedding = EXCLUDED.embedding, created_at = now()",
                    (MODELO, digest, sha, a_pgvector(v), caso))
    return len(filas)


def buscar_similares(conn: psycopg.Connection, consulta: DatosClinicos, vector: list[float], digest: str,
                     limite: int = 3, excluir: str | None = None) -> Busqueda:
    """Casos que superan el umbral, en orden. Nunca devuelve el propio caso consultado."""
    filas = conn.execute(
        f"SELECT c.external_id, c.confirmed_diagnosis, c.diagnosis_eye, c.confirmation_method, c.data, "
        f"1 - (e.embedding <=> %(vector)s::vector) FROM {_CON_VECTOR} WHERE c.pii_status = 'clean'",
        {"digest": digest, "vector": a_pgvector(vector)}).fetchall()
    puntos, sin_vector, consultados = [], 0, 0
    for caso_id, dx, ojo, forma, data, coseno in filas:
        datos = datos_clinicos(data)
        if caso_id == excluir or datos == consulta:
            continue
        if coseno is None:
            sin_vector += 1
            continue
        consultados += 1
        if (p := puntuar(coseno, consulta, datos)) >= UMBRAL:
            puntos.append((-p, caso_id, CasoSimilar(caso_id, dx, ojo, forma, comparar(consulta, datos))))
    puntos.sort(key=lambda x: x[:2])
    elegidos = [c for *_, c in puntos[:limite]]
    imagenes: dict[str, list[ImagenGuardada]] = {}
    for caso_id, *resto in conn.execute(
            "SELECT c.external_id, i.sha256, i.modality, i.eye, i.quality, i.relative_day FROM clinical.case_images i "
            "JOIN clinical.cases c ON c.id = i.case_id WHERE c.external_id = ANY(%s) ORDER BY i.eye, i.sha256",
            ([c.caso_id for c in elegidos],)):
        imagenes.setdefault(caso_id, []).append(ImagenGuardada(*resto))
    return Busqueda([replace(c, imagenes=imagenes.get(c.caso_id, [])) for c in elegidos], consultados, sin_vector)


def main() -> None:
    s = get_settings()
    digest = comprobar_modelo(s.ollama_url)
    with get_conn(s) as conn:
        print(f"Vectores de casos creados: {crear_vectores(conn, s.ollama_url, digest)}")


if __name__ == "__main__":
    main()
