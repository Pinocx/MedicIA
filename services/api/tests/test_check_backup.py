import hashlib

from app.migrate import apply_migrations
from app.tools.check_backup import comparar_tablas, comprobar_archivos, contar_tablas, sumas_citadas


def test_cuenta_todas_las_tablas(empty_db):
    apply_migrations(empty_db)
    r = contar_tablas(empty_db)
    assert r["ingest.documents"] == 0 and r["public.schema_migrations"] > 0 and "clinical.cases" in r


def test_compara_tablas_en_los_dos_sentidos():
    assert comparar_tablas({"a": 1, "b": 2}, {"a": 1, "b": 2}) == []
    assert len(comparar_tablas({"a": 1, "b": 2}, {"a": 0, "c": 3})) == 3


def test_detecta_archivos_ausentes_cortados_y_alterados(tmp_path):
    (tmp_path / "o/casos").mkdir(parents=True)
    bien, sha = b"original", hashlib.sha256(b"original").hexdigest()
    for nombre, b in (("casos/bien", bien), ("cortado", b"orig"), ("alterado", b"origina1")):
        (tmp_path / "o" / nombre).write_bytes(b)
    nombres = ("casos/bien", "cortado", "alterado", "falta")
    r = comprobar_archivos(tmp_path, {"o": dict.fromkeys(nombres, 8)}, dict.fromkeys(nombres, sha), "o")
    assert not any("bien" in x for x in r)
    assert "o/falta: falta" in r and "o/cortado: otro tamano" in r and "o/alterado: SHA-256 distinto" in r
    assert "o/falta: la base lo cita y no esta" in r


def test_reune_las_sumas_aunque_a_la_copia_le_falte_una_tabla(empty_db):
    apply_migrations(empty_db)
    empty_db.execute("INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic) "
                     "VALUES ('bibliography', 'k', 's', 'a.pdf', false)")
    assert sumas_citadas(empty_db) == {"k": "s"}
    empty_db.execute("DROP TABLE clinical.consultation_images")
    assert sumas_citadas(empty_db) == {"k": "s"}
