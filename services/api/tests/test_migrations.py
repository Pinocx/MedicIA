import json

import psycopg
import pytest

from app.migrate import MIGRATIONS_DIR, apply_migrations

INSERT = """
INSERT INTO clinical.cases (external_id, schema_version, is_synthetic, age_range, sex,
    confirmed_diagnosis, diagnosis_eye, confirmation_method, content_sha256, data)
VALUES (%(id)s, 1, %(syn)s, '60-69', 'F', %(dx)s, 'OD', 'ficticia', %(sha)s, %(data)s)
RETURNING id
"""


def valores(**cambios):
    return {"id": "CASO-SYN-1", "syn": True, "dx": "Glaucoma", "sha": "a" * 64,
            "data": json.dumps({"synthetic": True})} | cambios


def test_base_vacia_y_segunda_ejecucion(empty_db):
    assert apply_migrations(empty_db) == sorted(p.stem for p in MIGRATIONS_DIR.glob("*.sql"))
    assert apply_migrations(empty_db) == []


@pytest.mark.parametrize("con_doc_profile", [False, True])
def test_actualiza_una_base_antigua_sin_perder_datos(empty_db, con_doc_profile):
    empty_db.execute((MIGRATIONS_DIR / "0001_ingest_documents.sql").read_text(encoding="utf-8"))
    if con_doc_profile:
        empty_db.execute("ALTER TABLE ingest.documents ADD COLUMN doc_profile text NOT NULL "
                         "DEFAULT 'textbook' CHECK (doc_profile IN ('textbook', 'atlas'))")
    empty_db.execute("INSERT INTO ingest.documents (source_kind, original_object_key, sha256, is_synthetic)"
                     " VALUES ('bibliography', 'k', 's', false)")
    empty_db.commit()
    apply_migrations(empty_db)
    assert empty_db.execute("SELECT sha256, doc_profile FROM ingest.documents").fetchall() == [("s", "textbook")]
    empty_db.execute("UPDATE ingest.documents SET doc_profile = 'case_report'")


def test_migracion_modificada_se_rechaza(empty_db, tmp_path):
    f = tmp_path / "0001_x.sql"
    f.write_text("CREATE TABLE x (a int);")
    apply_migrations(empty_db, tmp_path)
    f.write_bytes(b"CREATE TABLE x (a bigint);")
    with pytest.raises(RuntimeError):
        apply_migrations(empty_db, tmp_path)


@pytest.mark.parametrize("cambios", [
    {"syn": False},
    {"data": json.dumps({"synthetic": False})},
    {"data": json.dumps({})},
    {"dx": "  "},
    {"dx": None},
])
def test_la_base_rechaza_casos_no_admitidos(empty_db, cambios):
    apply_migrations(empty_db)
    with pytest.raises(psycopg.IntegrityError):
        empty_db.execute(INSERT, valores(**cambios))


def test_caso_con_imagen_y_borrado_en_cascada(empty_db):
    apply_migrations(empty_db)
    case_id = empty_db.execute(INSERT, valores()).fetchone()[0]
    img = ("INSERT INTO clinical.case_images (case_id, modality, eye, object_key, sha256, media_type, size_bytes)"
           " VALUES (%s, 'oct', %s, 'k', %s, 'image/png', 10)")
    empty_db.execute(img, (case_id, "OD", "b" * 64))
    empty_db.commit()
    with pytest.raises(psycopg.errors.CheckViolation):
        empty_db.execute(img, (case_id, "ambos", "c" * 64))
    empty_db.rollback()
    empty_db.execute("DELETE FROM clinical.cases")
    assert empty_db.execute("SELECT count(*) FROM clinical.case_images").fetchone()[0] == 0
