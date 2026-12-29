import psycopg
import pytest

from app import embeddings
from app.config import Settings
from app.embeddings import DIMENSION, MODELO, MODELO_ID, a_pgvector, comprobar_modelo, embed_consulta, es_url_local
from app.ingest import embed
from app.ingest.chunk import Fragmento, Seccion, guardar
from app.ingest.extract import guardar_paginas
from app.ingest.pii_scan import revisar
from app.migrate import apply_migrations

DIGEST = MODELO_ID + "0" * 52
OTRO = "f" * 64
ABIERTO = ["open_access"]


def vector(n: int) -> list[float]:
    return [1.0 if i == n else 0.0 for i in range(DIMENSION)]


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


@pytest.fixture
def modelo(monkeypatch):
    """Sustituye al modelo y registra los textos que recibe."""
    recibidos = []

    def falso(_, textos):
        recibidos.extend(textos)
        return [vector(len(t)) for t in textos]

    monkeypatch.setattr(embed, "embed_fragmentos", falso)
    return recibidos


def dividir(conn, doc, n):
    guardar(conn, doc, [Seccion(0, "Doc", 1, "documento", None, 0, 1)],
            [Fragmento(0, 1, 1, "x" * i) for i in range(1, n + 1)])
    conn.commit()


def documento(conn, sha, n=3, pii="clean", derechos="open_access"):
    doc = conn.execute(
        "INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic, "
        "rights_status) VALUES ('bibliography', 'k', %s, %s, false, %s) RETURNING id", (sha, sha, derechos)).fetchone()[0]
    guardar_paginas(conn, doc, ["Texto."], "original")
    conn.execute("UPDATE ingest.documents SET pii_status = 'clean' WHERE id = %s", (doc,))
    dividir(conn, doc, n)
    conn.execute("UPDATE ingest.documents SET pii_status = %s WHERE id = %s", (pii, doc))
    conn.commit()
    return doc


def etapas(conn):
    return dict(conn.execute("SELECT sha256, stage FROM ingest.documents").fetchall())


def contar(conn):
    return conn.execute("SELECT count(*) FROM ingest.chunk_embeddings").fetchone()[0]


def test_guarda_vectores_e_indexa_solo_lo_permitido(db, modelo):
    documento(db, "a", 20)
    documento(db, "b", pii="flagged")
    documento(db, "c", derechos="personal_use")
    assert embed.procesar(db, "", ABIERTO, DIGEST) == 20 == contar(db)
    assert etapas(db) == {"a": "indexed", "b": "normalized", "c": "normalized"}
    assert embed.procesar(db, "", ABIERTO, DIGEST) == 0 and len(modelo) == 20
    cercano = db.execute("SELECT c.text FROM ingest.chunk_embeddings e JOIN ingest.chunks c ON c.id = e.chunk_id "
                         "ORDER BY e.embedding <=> %s::vector LIMIT 1", (a_pgvector(vector(2)),)).fetchone()
    assert cercano == ("xx",)


def test_omite_los_documentos_indicados(db, modelo):
    documento(db, "a")
    documento(db, "b")
    assert embed.procesar(db, "", ABIERTO, DIGEST, omitir=["b"]) == 3
    assert etapas(db) == {"a": "indexed", "b": "normalized"}


def test_si_se_interrumpe_conserva_los_lotes_y_continua(db, modelo, monkeypatch):
    documento(db, "a", 20)
    normal = embed.embed_fragmentos

    def corta(url, textos):
        if len(modelo) >= embed.LOTE:
            raise RuntimeError("Ollama cerrado")
        return normal(url, textos)

    monkeypatch.setattr(embed, "embed_fragmentos", corta)
    with pytest.raises(RuntimeError):
        embed.procesar(db, "", ABIERTO, DIGEST)
    assert contar(db) == embed.LOTE and etapas(db) == {"a": "normalized"}
    monkeypatch.setattr(embed, "embed_fragmentos", normal)
    assert embed.procesar(db, "", ABIERTO, DIGEST) == 4 and etapas(db) == {"a": "indexed"}


def test_otro_modelo_reemplaza_los_vectores_sin_mezclarlos(db, modelo):
    documento(db, "a")
    embed.procesar(db, "", ABIERTO, DIGEST)
    assert embed.procesar(db, "", ABIERTO, OTRO) == 3
    assert db.execute("SELECT DISTINCT model_digest FROM ingest.chunk_embeddings").fetchall() == [(OTRO,)]


def test_dividir_o_marcar_de_nuevo_retira_del_indice(db, modelo):
    doc = documento(db, "a")
    embed.procesar(db, "", ABIERTO, DIGEST)
    dividir(db, doc, 2)
    assert contar(db) == 0 and etapas(db) == {"a": "normalized"}
    embed.procesar(db, "", ABIERTO, DIGEST)
    db.execute("UPDATE ingest.pages SET text = 'Patient name: Ana Ejemplo'")
    db.commit()
    assert revisar(db, ABIERTO, force=True)["flagged"] == 1
    assert contar(db) == 0 and etapas(db) == {"a": "normalized"}


def test_la_base_exige_la_dimension(db):
    documento(db, "a", 1)
    with pytest.raises(psycopg.errors.DataException):
        db.execute("INSERT INTO ingest.chunk_embeddings SELECT id, 'm', %s, '[1,2]' FROM ingest.chunks", (DIGEST,))


@pytest.mark.parametrize("url, local", [
    ("http://localhost:11434", True), ("http://host.docker.internal:11434", True),
    ("http://localhost.ejemplo.invalid", False), ("http://localhost@ejemplo.invalid", False),
    ("https://ejemplo.invalid", False)])
def test_solo_admite_ollama_local(url, local):
    assert es_url_local(url) is local
    datos = {"postgres_password": "x", "minio_root_user": "x", "minio_root_password": "x", "ollama_url": url}
    if local:
        assert Settings(**datos).ollama_url == url
    else:
        with pytest.raises(ValueError):
            Settings(**datos)
        with pytest.raises(ValueError):
            embeddings.embed(url, MODELO, ["x"])


@pytest.mark.parametrize("modelos, error", [
    ([], "ollama pull"), ([{"name": MODELO, "digest": OTRO}], "ADR-0005")])
def test_exige_el_modelo_evaluado(monkeypatch, modelos, error):
    monkeypatch.setattr(embeddings, "_pedir", lambda *_: {"models": modelos})
    with pytest.raises(RuntimeError, match=error):
        comprobar_modelo("")


def test_consulta_con_instruccion_y_respuesta_comprobada(monkeypatch):
    pedidos = []

    def falso(url, ruta, cuerpo):
        pedidos.append(cuerpo)
        return {"embeddings": [[3.0] + [0.0] * (DIMENSION - 1)]}

    monkeypatch.setattr(embeddings, "_pedir", falso)
    assert embed_consulta("", "glaucoma")[0] == 1.0
    assert pedidos[0]["input"][0].startswith("Instruct: ") and pedidos[0]["input"][0].endswith("Query:glaucoma")
    assert pedidos[0]["truncate"] is False
    monkeypatch.setattr(embeddings, "_pedir", lambda *_: {"embeddings": [[1.0, 2.0]]})
    with pytest.raises(RuntimeError, match="dimensiones"):
        embed_consulta("", "x")
    with pytest.raises(RuntimeError, match="incompleta"):
        embeddings.embed("", MODELO, ["a", "b"])
