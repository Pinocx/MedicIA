import os
import uuid

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.embeddings import DIMENSION, a_pgvector  # noqa: E402
from app.ingest.chunk import Fragmento, Seccion, guardar  # noqa: E402
from app.ingest.extract import guardar_paginas  # noqa: E402
from app.main import app  # noqa: E402
from app.migrate import apply_migrations  # noqa: E402
from app.search import bibliography  # noqa: E402
from app.search.bibliography import fusionar, por_palabras, repartir, variar  # noqa: E402
from app.db import conexion  # noqa: E402
from app.tools.evaluate_search import SIN_ACIERTO, primera  # noqa: E402

DIGEST = "a" * 64


def vector(n: int) -> list[float]:
    return [1.0 if i == n else 0.0 for i in range(DIMENSION)]


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


@pytest.fixture
def modelo(monkeypatch):
    """Consulta mas cercana al fragmento 0 de cada documento."""
    monkeypatch.setattr(bibliography, "comprobar_modelo", lambda _: DIGEST)
    monkeypatch.setattr(bibliography, "embed_consulta", lambda *_: vector(0))


@pytest.fixture
def cliente(db):
    app.dependency_overrides[conexion] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def documento(conn, nombre, textos, titulo="Discussion", pii="clean", digest=DIGEST,
              tipo="textbook"):
    """Un fragmento por pagina; el fragmento i lleva el vector i."""
    doc = conn.execute(
        "INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic, "
        "rights_status, doc_profile) VALUES ('bibliography', 'k', %s, %s, false, 'open_access', %s) RETURNING id",
        (nombre, nombre + ".pdf", tipo)).fetchone()[0]
    guardar_paginas(conn, doc, textos, "original")
    conn.execute("UPDATE ingest.documents SET pii_status = 'clean' WHERE id = %s", (doc,))
    guardar(conn, doc, [Seccion(0, nombre, 1, "documento", None, 0, 1),
                        Seccion(1, titulo, 1, "encabezado", 0, 0, 1)],
            [Fragmento(1, i, i, t) for i, t in enumerate(textos, 1)])
    for i, (c,) in enumerate(conn.execute(
            "SELECT id FROM ingest.chunks WHERE document_id = %s ORDER BY ordinal", (doc,)).fetchall()):
        conn.execute("INSERT INTO ingest.chunk_embeddings VALUES (%s, 'm', %s, %s::vector)",
                     (c, digest, a_pgvector(vector(i))))
    # La base no admite un documento marcado como 'indexed'.
    conn.execute("UPDATE ingest.documents SET stage = %s, pii_status = %s WHERE id = %s",
                 ("indexed" if pii == "clean" else "normalized", pii, doc))
    conn.commit()
    return doc


def preguntar(cliente, pregunta, **extra):
    r = cliente.post("/bibliography/search", json={"pregunta": pregunta, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_toda_cita_abre_el_fragmento_guardado(db, modelo, cliente):
    documento(db, "Glaucoma", ["Raised intraocular pressure.", "Topical timolol was started."])
    cuerpo = preguntar(cliente, "timolol")
    assert cuerpo["aviso"] is None and len(cuerpo["resultados"]) == 2
    for r in cuerpo["resultados"]:
        fila = db.execute("SELECT c.text, p.text, c.page_start FROM ingest.chunks c JOIN ingest.pages p "
                          "ON p.document_id = c.document_id AND p.page_number = c.page_start WHERE c.id = %s",
                          (r["chunk_id"],)).fetchone()
        assert fila == (r["texto"], r["texto"], r["pagina_inicio"])
        assert (r["documento"], r["seccion"], r["archivo"]) == ("Glaucoma", ["Discussion"], "Glaucoma.pdf")
        cita = cliente.get(f"/bibliography/chunks/{r['chunk_id']}").json()
        assert cita == {k: v for k, v in r.items() if k != "encontrado_por"}
    # Hallado de las dos formas, supera al mas cercano solo por significado.
    assert cuerpo["resultados"][0]["encontrado_por"] == ["significado", "palabras"]


def test_cita_inexistente_o_no_visible_da_404(db, modelo, cliente):
    documento(db, "Marcado", ["Timolol."], pii="flagged")
    oculto = db.execute("SELECT id FROM ingest.chunks").fetchone()[0]
    assert cliente.get(f"/bibliography/chunks/{oculto}").status_code == 404
    assert cliente.get(f"/bibliography/chunks/{uuid.uuid4()}").status_code == 404
    assert preguntar(cliente, "timolol")["resultados"] == []


def test_no_devuelve_referencias_ni_apartados_administrativos(db, modelo, cliente):
    for i, t in enumerate(["❚ REFERENCES", "7. Bibliografía", "Authors’ contributions", "Consent for publication"]):
        documento(db, f"D{i}", ["Timolol trial."], titulo=t)
    assert preguntar(cliente, "timolol")["resultados"] == []
    documento(db, "Util", ["Timolol trial."], titulo="Referral and discussion")
    assert [r["documento"] for r in preguntar(cliente, "timolol")["resultados"]] == ["Util"]


def test_ignora_vectores_de_otro_modelo(db, modelo, cliente):
    documento(db, "Viejo", ["Texto cualquiera."], digest="b" * 64)
    assert preguntar(cliente, "timolol")["resultados"] == []


@pytest.mark.parametrize("error", [OSError("cerrado"), RuntimeError("falta el modelo")])
def test_sin_ollama_busca_por_palabras_y_avisa(db, cliente, monkeypatch, error):
    documento(db, "A", ["Topical timolol.", "Otra cosa."])

    def falla(_):
        raise error

    monkeypatch.setattr(bibliography, "comprobar_modelo", falla)
    cuerpo = preguntar(cliente, "timolol")
    assert "solo se buscó por palabras" in cuerpo["aviso"]
    assert [r["encontrado_por"] for r in cuerpo["resultados"]] == [["palabras"]]


def test_palabras_en_dos_idiomas_y_las_raras_pesan_mas(db):
    documento(db, "A", ["Las úlceras corneales y la retina.", "The retinal detachments and the retina.",
                        "La retina.", "Providencia stuartii en la retina."])

    def textos(pregunta):
        ids = por_palabras(db, pregunta)
        t = dict(db.execute("SELECT id, text FROM ingest.chunks").fetchall())
        return [t[i] for i in ids]

    assert textos("úlcera corneal") == ["Las úlceras corneales y la retina."]
    assert textos("detachment") == ["The retinal detachments and the retina."]
    assert textos("retina con stuartii")[0].startswith("Providencia")
    assert textos("de la the and") == []
    assert textos("' | & ! :* \\") == []


def test_una_coincidencia_casual_no_altera_el_orden(db, modelo, cliente):
    documento(db, "A", ["Retinal detachment.", "Nerve palsy."])
    r = preguntar(cliente, "nerve sordera marcha temblor")["resultados"]
    assert [(x["texto"], x["encontrado_por"]) for x in r] == [
        ("Retinal detachment.", ["significado"]), ("Nerve palsy.", ["significado"])]
    assert preguntar(cliente, "nerve palsy")["resultados"][0]["texto"] == "Nerve palsy."


def test_fusion_premia_aparecer_en_las_dos_listas():
    a, b, c = (uuid.UUID(int=i) for i in range(3))
    assert fusionar([a, b], [b, c]) == [b, a, c]
    assert fusionar([], []) == []


@pytest.mark.parametrize("cuerpo", [
    {"pregunta": "  "}, {"pregunta": "x" * 2001}, {"pregunta": "glaucoma", "limite": 0},
    {"pregunta": "glaucoma", "limite": 21}])
def test_rechaza_consultas_no_validas(cliente, cuerpo):
    assert cliente.post("/bibliography/search", json=cuerpo).status_code == 422


def test_respeta_el_limite(db, modelo, cliente):
    documento(db, "A", [f"Timolol {i}." for i in range(8)])
    assert len(preguntar(cliente, "timolol")["resultados"]) == 5
    assert len(preguntar(cliente, "timolol", limite=2)["resultados"]) == 2


@pytest.mark.parametrize("limite, libros, reportes, esperado", [
    (5, 9, 9, (3, 2)), (10, 9, 9, (6, 4)), (4, 9, 9, (3, 1)), (2, 9, 9, (1, 1)), (1, 9, 9, (1, 0)),
    (5, 9, 1, (4, 1)), (5, 1, 9, (1, 4)), (5, 0, 2, (0, 2)), (1, 0, 9, (0, 1)), (5, 0, 0, (0, 0))])
def test_reparto_de_lugares(limite, libros, reportes, esperado):
    r = repartir([f"L{i}" for i in range(libros)], [f"R{i}" for i in range(reportes)], limite)
    assert (sum(x[0] == "L" for x in r), sum(x[0] == "R" for x in r)) == esperado
    assert r == sorted(r)  # libros primero y cada grupo en su orden


def test_los_libros_no_tapan_a_los_reportes(db, modelo, cliente):
    for i in range(8):
        documento(db, f"Libro {i}", ["Timolol en glaucoma."])
    documento(db, "Caso", ["Otra cosa.", "Rare timolol reaction."], tipo="case_report")
    r = preguntar(cliente, "timolol")["resultados"]
    assert [x["tipo"] for x in r] == ["textbook"] * 3 + ["case_report"] * 2


def test_primera_posicion_correcta():
    assert primera(["a", "b"], {"b"}) == 2 and primera(["a"], {"z"}) == SIN_ACIERTO


def test_muestra_varios_libros_antes_de_repetir_uno(db, modelo, cliente):
    documento(db, "uno", ["glaucoma y su tratamiento", "glaucoma y sus causas"])
    documento(db, "dos", ["otra cosa", "glaucoma en general"])
    r = preguntar(cliente, "glaucoma", limite=3)["resultados"]
    assert [x["documento"] for x in r][:2] in (["uno", "dos"], ["dos", "uno"]) and len(r) == 3


def test_variar_conserva_el_orden_y_no_pierde_fragmentos(db):
    ids = []
    for nombre in ("uno", "dos"):
        doc = documento(db, nombre, ["a", "b"])
        ids += [i for i, in db.execute("SELECT id FROM ingest.chunks WHERE document_id = %s ORDER BY ordinal", (doc,))]
    a1, a2, b1, b2 = ids
    assert variar(db, [a2, a1, b1, b2]) == [a2, b1, a1, b2] and variar(db, []) == []
