"""Busqueda en la bibliografia por significado y por palabras, con citas (MIA-07).

Cada resultado es un fragmento guardado: la cita sale de la base, nunca se redacta.
El orden indica relevancia para la pregunta, no probabilidad de enfermedad.
"""
import re
import uuid
from dataclasses import dataclass

import psycopg

from ..embeddings import a_pgvector, comprobar_modelo, embed_consulta

CANDIDATOS = 50  # por cada forma de busqueda, antes de combinarlas
K_RRF = 60       # valor habitual de Reciprocal Rank Fusion
# Parte minima del peso de la pregunta que debe contener un fragmento para que sus
# palabras influyan. Sin ella, las coincidencias casuales entre una pregunta en
# espanol y un texto en ingles empeoran el orden (medido con evaluate_search).
COBERTURA = 0.5

# Apartados sin contenido clinico: una lista de referencias no respalda una afirmacion.
SIN_CONTENIDO = (
    "^(references?|referencias|referenciasbibliográficas|bibliograf[ií]a|bibliography|authordetails|"
    "authors?contributions?|funding|acknowledge?ments?|agradecimientos|disclosures?|competinginterests?|"
    "conflicts?ofinterests?|declarationofcompetinginterest|additionalinformation|"
    "(availabilityofdata|dataavailability).*|consent(forpublication|toparticipate)?|"
    "ethicsapproval.*|publishersnote)$")

# Los reportes de casos se buscan aparte: son pocos fragmentos y los libros los tapaban (medido con
# evaluate_search). Ademas son otra clase de evidencia: un caso suelto, a menudo raro (ADR-0004).
REPORTE = "case_report"
REPORTES_DE_CADA_5 = 2

# Unico punto que decide que fragmentos se pueden mostrar o citar.
VISIBLES = """
    ingest.chunks c
    JOIN ingest.documents d ON d.id = c.document_id AND d.stage = 'indexed' AND d.pii_status = 'clean'
    JOIN ingest.sections s ON s.id = c.section_id
"""
_CLINICOS = r"regexp_replace(lower(s.title), '[^[:alpha:]]', '', 'g') !~ %(sin_contenido)s"
_GRUPO = f"(%(reportes)s::boolean IS NULL OR (d.doc_profile = '{REPORTE}') = %(reportes)s)"


@dataclass(frozen=True)
class Resultado:
    chunk_id: uuid.UUID
    documento: str
    archivo: str
    tipo: str  # doc_profile: 'case_report', 'textbook', 'guideline'...
    seccion: list[str]  # de la mas general a la mas concreta
    pagina_inicio: int  # posicion en el PDF, no el numero impreso
    pagina_fin: int
    texto: str
    encontrado_por: list[str]


def por_significado(conn: psycopg.Connection, vector: list[float], digest: str,
                    reportes: bool | None = None) -> list[uuid.UUID]:
    """'reportes': solo reportes de casos, solo el resto o, sin valor, todo."""
    return [f[0] for f in conn.execute(
        f"SELECT c.id FROM {VISIBLES} JOIN ingest.chunk_embeddings e ON e.chunk_id = c.id "
        f"WHERE e.model_digest = %(digest)s AND {_CLINICOS} AND {_GRUPO} "
        "ORDER BY e.embedding <=> %(vector)s::vector, c.id LIMIT %(n)s",
        {"digest": digest, "vector": a_pgvector(vector), "sin_contenido": SIN_CONTENIDO, "reportes": reportes,
         "n": CANDIDATOS})]


def por_palabras(conn: psycopg.Connection, pregunta: str, cobertura: float = 0,
                 reportes: bool | None = None) -> list[uuid.UUID]:
    """Suma el peso de cada palabra hallada; las palabras raras pesan mas."""
    palabras = list({p for p in re.findall(r"\w+", pregunta.lower()) if len(p) > 1})
    return [f[0] for f in conn.execute(f"""
        WITH palabras AS (
            -- Se descartan las palabras vacias en cualquiera de los dos idiomas.
            SELECT DISTINCT plainto_tsquery('spanish', p) || plainto_tsquery('english', p) AS q
            FROM unnest(%(palabras)s::text[]) p
            WHERE to_tsvector('spanish', p) <> '' AND to_tsvector('english', p) <> ''
        ), visibles AS MATERIALIZED (
            SELECT c.id, c.tsv FROM {VISIBLES} WHERE {_CLINICOS} AND {_GRUPO}
        ), aciertos AS (
            SELECT v.id, p.q FROM visibles v JOIN palabras p ON v.tsv @@ p.q
        ), pesos AS (
            -- Una palabra que no aparece en ningun fragmento pesa como si apareciera en uno.
            SELECT p.q, ln(1 + (SELECT count(*) FROM visibles)::float / greatest(count(a.id), 1)) AS peso
            FROM palabras p LEFT JOIN aciertos a USING (q) GROUP BY p.q
        )
        SELECT id FROM aciertos JOIN pesos USING (q) GROUP BY id
        HAVING sum(peso) >= %(cobertura)s * (SELECT sum(peso) FROM pesos)
        ORDER BY sum(peso) DESC, id LIMIT %(n)s""",
        {"palabras": palabras, "cobertura": cobertura, "sin_contenido": SIN_CONTENIDO,
         "reportes": reportes, "n": CANDIDATOS})]


def fusionar(*listas: list[uuid.UUID]) -> list[uuid.UUID]:
    """Reciprocal Rank Fusion: combina posiciones, porque las escalas no son comparables."""
    puntos: dict[uuid.UUID, float] = {}
    for lista in listas:
        for i, x in enumerate(lista, 1):
            puntos[x] = puntos.get(x, 0) + 1 / (K_RRF + i)
    return sorted(puntos, key=lambda x: -puntos[x])


def variar(conn: psycopg.Connection, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    """Primero el mejor fragmento de cada documento; los demas quedan al final, en su orden."""
    documento = dict(conn.execute("SELECT id, document_id FROM ingest.chunks WHERE id = ANY(%s)", (ids,)).fetchall())
    vistos: set = set()
    primeros, resto = [], []
    for i in ids:
        (resto if documento.get(i) in vistos else primeros).append(i)
        vistos.add(documento.get(i))
    return primeros + resto


def repartir(libros: list[uuid.UUID], reportes: list[uuid.UUID], limite: int) -> list[uuid.UUID]:
    """Primero los libros y despues los reportes, con lugares reservados; lo que a uno le sobra lo usa el otro."""
    para_reportes = max(limite * REPORTES_DE_CADA_5 // 5, 1 if limite > 1 else 0)
    n = min(len(libros), limite - min(para_reportes, len(reportes)))
    return libros[:n] + reportes[:limite - n]


def abrir(conn: psycopg.Connection, ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """Datos de la cita de cada fragmento. Los que no existen o no se pueden mostrar no aparecen."""
    filas = conn.execute(f"""
        WITH RECURSIVE ruta AS (
            SELECT c.id AS chunk_id, s.id, s.parent_id, s.title, s.level
            FROM {VISIBLES} WHERE c.id = ANY(%(ids)s)
            UNION ALL
            SELECT r.chunk_id, p.id, p.parent_id, p.title, p.level
            FROM ruta r JOIN ingest.sections p ON p.id = r.parent_id
        )
        SELECT c.id, d.source_path, d.doc_profile, c.page_start, c.page_end, c.text, array_agg(r.title ORDER BY r.level)
        FROM {VISIBLES} JOIN ruta r ON r.chunk_id = c.id GROUP BY c.id, d.id""", {"ids": ids}).fetchall()
    return {i: {"documento": titulos[0], "archivo": archivo, "tipo": tipo, "seccion": titulos[1:],
                "pagina_inicio": ini, "pagina_fin": fin, "texto": texto}
            for i, archivo, tipo, ini, fin, texto, titulos in filas}


def buscar(conn: psycopg.Connection, url: str, pregunta: str, limite: int = 5) -> tuple[list[Resultado], str | None]:
    """Resultados y, si solo se pudo buscar por palabras, un aviso para mostrar."""
    aviso, vector = None, None
    try:
        digest = comprobar_modelo(url)
        vector = embed_consulta(url, pregunta)
    except (OSError, RuntimeError):  # Ollama cerrado, sin el modelo o con otra version
        aviso = "La búsqueda por significado no está disponible; solo se buscó por palabras."
    modos: dict[str, set] = {"significado": set(), "palabras": set()}
    grupos = []
    for reportes in (False, True):
        significado = por_significado(conn, vector, digest, reportes) if vector else []
        palabras = por_palabras(conn, pregunta, COBERTURA if vector else 0, reportes)
        modos["significado"].update(significado)
        modos["palabras"].update(palabras)
        lista = fusionar(significado, palabras)
        # Varios libros explican lo mismo: verlos juntos ayuda mas que repetir uno (medido con evaluate_search).
        grupos.append(lista if reportes else variar(conn, lista))
    elegidos = repartir(*grupos, limite)
    datos = abrir(conn, elegidos)
    return [Resultado(chunk_id=i, **datos[i], encontrado_por=[m for m, ids in modos.items() if i in ids])
            for i in elegidos if i in datos], aviso
