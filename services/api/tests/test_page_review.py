"""Revision de paginas marcadas. Los datos de pacientes son inventados."""
import hashlib
import uuid

import pytest

from app.ingest import chunk
from app.ingest.extract import guardar_paginas
from app.ingest.pii_scan import revisar
from app.ingest.review import excluidas
from test_cited_pages import Minio, minio, pdf  # noqa: F401
from test_search import cliente, db  # noqa: F401

MARCADA = "Patient name: John Ficticio. The patient had glaucoma."
RUTA = "/bibliography/flagged"


@pytest.fixture
def doc(db, minio):  # noqa: F811
    contenido = pdf("red", "blue", "green")
    minio.objetos["k"] = contenido
    id = db.execute(
        "INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic, "
        "rights_status, stage) VALUES ('bibliography', 'k', %s, 'a/libro.pdf', false, 'open_access', 'normalized') "
        "RETURNING id", (hashlib.sha256(contenido).hexdigest(),)).fetchone()[0]
    guardar_paginas(db, id, ["Texto uno.", MARCADA, "Born on 3 May 1960, the patient was treated."], "original")
    db.commit()
    revisar(db, ["open_access"])
    db.commit()
    return id


def estado(db, doc):  # noqa: F811
    return db.execute("SELECT pii_status, stage FROM ingest.documents WHERE id = %s", (doc,)).fetchone()


def decidir(cliente, doc, pagina, decision):  # noqa: F811
    return cliente.post(f"{RUTA}/{doc}/pages/{pagina}", json={"decision": decision})


def test_el_documento_se_libera_solo_con_todas_las_paginas_decididas(db, cliente, doc):  # noqa: F811
    (d,) = cliente.get(RUTA).json()
    assert (d["pendientes"], d["total_paginas"], [p["pagina"] for p in d["paginas"]]) == (2, 3, [2, 3])
    assert "John" not in cliente.get(RUTA).text
    assert decidir(cliente, doc, 2, "excluir").json()[0]["pendientes"] == 1
    assert estado(db, doc) == ("flagged", "normalized")
    assert decidir(cliente, doc, 3, "no_es_paciente").json()[0]["pendientes"] == 0
    assert estado(db, doc) == ("clean", "normalized") and excluidas(db, doc) == {2}


def test_la_pagina_excluida_no_llega_a_los_fragmentos(db, cliente, doc, monkeypatch):  # noqa: F811
    decidir(cliente, doc, 2, "excluir")
    decidir(cliente, doc, 3, "no_es_paciente")
    monkeypatch.setattr(chunk, "leer_marcadores", lambda _: [chunk.Titulo(1, "Patient John", 2), chunk.Titulo(1, "Otro", 3)])

    class Copia:
        def fget_object(self, *_):
            pass

    s = type("S", (), {"minio_bucket_normalized": "n", "minio_bucket_originals": "o"})
    assert chunk.procesar(db, Copia(), s, ["open_access"])["con error"] == 0
    textos = " ".join(t for t, in db.execute("SELECT text FROM ingest.chunks UNION ALL SELECT title FROM ingest.sections"))
    assert "Texto uno" in textos and "treated" in textos and "John" not in textos
    # Un fragmento que va de la 1 a la 3 no deja abrir la 2.
    db.execute("UPDATE ingest.documents SET stage = 'indexed'")
    db.execute("UPDATE ingest.chunks SET page_start = 1, page_end = 3")
    db.commit()
    id = db.execute("SELECT id FROM ingest.chunks LIMIT 1").fetchone()[0]
    assert [cliente.get(f"/bibliography/chunks/{id}/pages/{n}").status_code for n in (1, 2, 3)] == [200, 404, 200]


def test_cambiar_de_opinion_borra_los_fragmentos(db, cliente, doc):  # noqa: F811
    for n in (2, 3):
        decidir(cliente, doc, n, "no_es_paciente")
    s = db.execute("INSERT INTO ingest.sections (document_id, ordinal, level, title, page_number, origin) "
                   "VALUES (%s, 0, 0, 'x', 1, 'documento') RETURNING id", (doc,)).fetchone()[0]
    db.execute("INSERT INTO ingest.chunks (document_id, section_id, ordinal, page_start, page_end, text) "
               "VALUES (%s, %s, 1, 2, 2, 'x')", (doc, s))
    db.execute("UPDATE ingest.documents SET stage = 'indexed'")
    db.commit()
    decidir(cliente, doc, 2, "excluir")
    assert estado(db, doc) == ("clean", "normalized")
    assert db.execute("SELECT count(*) FROM ingest.chunks").fetchone() == (0,)
    assert db.execute("SELECT count(*) FROM ingest.pii_reviews").fetchone() == (3,)


def test_volver_a_detectar_respeta_la_decision_pero_no_si_cambia_el_texto(db, cliente, doc):  # noqa: F811
    for n in (2, 3):
        decidir(cliente, doc, n, "no_es_paciente")
    assert revisar(db, ["open_access"], force=True) == {"clean": 1, "flagged": 0}
    guardar_paginas(db, doc, ["Texto uno.", MARCADA + " Cambio.", "Limpia."], "original")
    db.commit()
    assert revisar(db, ["open_access"]) == {"clean": 0, "flagged": 1}


def test_admitir_vale_solo_para_lo_que_se_vio(db, cliente, doc):  # noqa: F811
    for n in (2, 3):
        decidir(cliente, doc, n, "no_es_paciente")
    db.execute("UPDATE ingest.pii_reviews SET kinds = '{otro}' WHERE page_number = 2")
    db.commit()
    assert revisar(db, ["open_access"], force=True) == {"clean": 0, "flagged": 1}


def test_solo_se_ven_y_se_deciden_paginas_marcadas(db, cliente, doc):  # noqa: F811
    r = cliente.get(f"{RUTA}/{doc}/pages/2")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert cliente.get(f"{RUTA}/{doc}/pages/1").status_code == 404
    assert decidir(cliente, doc, 1, "excluir").status_code == 404
    assert decidir(cliente, uuid.uuid4(), 2, "excluir").status_code == 404
    assert decidir(cliente, doc, 2, "quizas").status_code == 422
