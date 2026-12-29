import psycopg
import pytest

from app.ingest.pii_scan import revisar
from app.migrate import apply_migrations
from app.privacy.pii import detectar, detectar_en_bibliografia

ABIERTO = ["open_access"]


def test_detecta_el_ejemplo_con_datos_falsos(synthetic_dir):
    texto = (synthetic_dir / "pii_negative_tests/historia_con_pii_falsa.txt").read_text(encoding="utf-8")
    assert {"nombre", "documento", "fecha"} <= set(detectar_en_bibliografia(texto))


def test_la_guia_sintetica_esta_limpia(synthetic_dir):
    texto = (synthetic_dir / "bibliografia/guia-glaucoma-sintetica.md").read_text(encoding="utf-8")
    assert detectar_en_bibliografia(texto) == []


@pytest.mark.parametrize("texto, tipo", [
    ("On 8 March 2020, the patient was re-examined.", "fecha"),
    ("The patient underwent\nsurgery on January 5, 2020.", "fecha"),
    ("La paciente acudió el 3 de abril de 2019 por dolor.", "fecha"),
    ("El paciente ingresó el 03/04/2019.", "fecha"),
    ("Fig. 2 Eye images. a Image taken on 16 February 2020.", "fecha"),
    ("DOB: 01/01/1900", "fecha"),
    ("Medical record number: 000123", "documento"),
    ("Patient name: John Example", "nombre"),
    ("The patient (J.S.) complained of pain.", "nombre"),
    ("Mrs. Example presented with blurred vision.", "nombre"),
    ("The patient can be reached at x@example.invalid", "contacto"),
    ("Vive en la calle Inventada 123", "direccion"),
])
def test_marca_datos_de_pacientes(texto, tipo):
    assert tipo in detectar_en_bibliografia(texto)


@pytest.mark.parametrize("texto", [
    "Corresponding author: Ana Ejemplo, E-mail: a@example.invalid, Phone: 000 000 0000",
    "Received: 9 March 2019 / Accepted: 29 July 2019. The patient gave consent.",
    "Review began 03/17/2026 Review ended 04/05/2026 Abstract The patient had pain.",
    "The patient had pain.\nHow to cite this article\nEjemplo A, Prueba B, et al. (July 11, 2020) He presented",
    "Abstract He presented with pain\nMobile phone: 0000 000 000, E-mail: a@example.invalid",
    "We thank Dr Example and Mr. Example for the images.",
    "10.1016/S0161-6420(92)32010-X. Ophthalmology 1992;99:63-67.",
    "The patient had 0.86/0.78 in the right eye.",
    "Paciente: Varón de 60 años con dolor.",
    "In March 2020 the patient improved.",
    "Between 1 May 2010 and 3 June 2012, 40 patients were studied.",
])
def test_admite_datos_de_autores_y_texto_clinico(texto):
    assert detectar_en_bibliografia(texto) == []


def test_las_reglas_de_casos_reconocen_meses_en_ingles():
    assert detectar("Seen on January 5, 2020") == detectar("5 April 2020") == ["fecha"]


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def documento(conn, sha, *paginas, derechos="open_access"):
    doc = conn.execute(
        "INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic, "
        "rights_status, stage) VALUES ('bibliography', 'k', %s, %s, false, %s, 'normalized') RETURNING id",
        (sha, sha, derechos)).fetchone()[0]
    for n, t in enumerate(paginas, 1):
        conn.execute("INSERT INTO ingest.pages VALUES (%s, %s, %s, 'original')", (doc, n, t))
    conn.commit()
    return doc


def estados(conn):
    return dict(conn.execute("SELECT sha256, pii_status FROM ingest.documents").fetchall())


def test_revisa_guarda_pagina_y_tipo_y_no_muestra_el_texto(db, capsys):
    documento(db, "a", "Glaucoma.", "Patient name: John Secreto")
    documento(db, "b", "Glaucoma.")
    documento(db, "c", "")
    documento(db, "d", "Glaucoma.", derechos="personal_use")
    assert revisar(db, ABIERTO, dry_run=True) == {"clean": 1, "flagged": 1}
    assert set(estados(db).values()) == {"pending"}
    assert revisar(db, ABIERTO) == {"clean": 1, "flagged": 1}
    assert estados(db) == {"a": "flagged", "b": "clean", "c": "pending", "d": "pending"}
    assert db.execute("SELECT page_number, kind FROM ingest.pii_findings").fetchall() == [(2, "nombre")]
    assert "Secreto" not in capsys.readouterr().out
    assert revisar(db, ABIERTO) == {"clean": 0, "flagged": 0}
    assert revisar(db, ABIERTO, force=True) == {"clean": 1, "flagged": 1}


@pytest.mark.parametrize("estado", ["pending", "flagged"])
def test_la_base_impide_indexar_lo_dudoso(db, estado):
    doc = documento(db, "a", "x")
    db.execute("UPDATE ingest.documents SET pii_status = %s", (estado,))
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute("UPDATE ingest.documents SET stage = 'indexed' WHERE id = %s", (doc,))
    db.execute("UPDATE ingest.documents SET pii_status = 'clean'")
    db.execute("UPDATE ingest.documents SET stage = 'indexed' WHERE id = %s", (doc,))
