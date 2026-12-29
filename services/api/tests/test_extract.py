from types import SimpleNamespace

import pytest
from minio.error import S3Error
from pypdf import PageObject
from pypdf.errors import LimitReachedError

from app.ingest.extract import DERECHOS_CONFIRMADOS, leer_paginas, limpiar, pendientes, procesar
from app.migrate import apply_migrations

S = SimpleNamespace(minio_bucket_originals="originals", minio_bucket_normalized="normalized")


def pdf(*textos: str) -> bytes:
    """PDF minimo con un texto ASCII por pagina."""
    n = len(textos)
    hijos = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Count {n} /Kids [{hijos}] >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, t in enumerate(textos):
        flujo = f"BT /F1 12 Tf 50 700 Td ({t}) Tj ET" if t else ""
        objs += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents {5 + 2 * i} 0 R "
                 "/Resources << /Font << /F1 3 0 R >> >> >>",
                 f"<< /Length {len(flujo)} >>\nstream\n{flujo}\nendstream"]
    out, pos = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        pos.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{p:010d} 00000 n \n".encode() for p in pos)
    return out + f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


class FakeMinio:
    def __init__(self, objetos):
        self.objetos = objetos

    def stat_object(self, bucket, key):
        if (bucket, key) not in self.objetos:
            raise S3Error(None, "NoSuchKey", "", "", "", "")

    def fget_object(self, bucket, key, path):
        with open(path, "wb") as f:
            f.write(self.objetos[bucket, key])


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def registrar(conn, sha, derechos="open_access"):
    conn.execute("INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, "
                 "is_synthetic, rights_status) VALUES ('bibliography', %s, %s, %s, false, %s)",
                 (f"{sha}.pdf", sha, f"{sha}.pdf", derechos))
    conn.commit()


def paginas(conn):
    return conn.execute("SELECT d.sha256, p.page_number, p.text, p.text_source FROM ingest.pages p "
                        "JOIN ingest.documents d ON d.id = p.document_id ORDER BY 1, 2").fetchall()


def test_conserva_la_numeracion_con_paginas_vacias(tmp_path):
    f = tmp_path / "x.pdf"
    f.write_bytes(pdf("uno", "", "tres"))
    assert leer_paginas(f) == ["uno", "", "tres"]


def test_pagina_que_supera_el_limite_se_lee_con_pdfium(tmp_path, monkeypatch):
    f = tmp_path / "x.pdf"
    f.write_bytes(pdf("uno", "dos", "tres"))
    original = PageObject.extract_text

    def limitado(self, *args, **kwargs):
        texto = original(self, *args, **kwargs)
        if texto == "dos":
            raise LimitReachedError("limite")
        return texto

    monkeypatch.setattr(PageObject, "extract_text", limitado)
    assert leer_paginas(f) == ["uno", "dos", "tres"]


def test_otro_error_de_pagina_no_se_oculta(tmp_path, monkeypatch):
    f = tmp_path / "x.pdf"
    f.write_bytes(pdf("uno"))

    def falla(self, *args, **kwargs):
        raise ValueError("danada")

    monkeypatch.setattr(PageObject, "extract_text", falla)
    with pytest.raises(ValueError):
        leer_paginas(f)


def test_limpia_lo_que_postgres_no_admite():
    assert limpiar("orbita\x02ria\r\nuna\tb\x0c") == "orbitaria\nuna\tb"
    assert limpiar(" a\x00b\ud800 ñ ") == "ab ñ"


def test_guarda_documento_y_pagina_y_prefiere_el_ocr(db):
    registrar(db, "a")
    registrar(db, "b")
    client = FakeMinio({("originals", "a.pdf"): pdf("a1", "a2"), ("originals", "b.pdf"): pdf(""),
                        ("normalized", "b/ocr.pdf"): pdf("b1")})
    assert procesar(db, client, S, pendientes(db, DERECHOS_CONFIRMADOS))["extraidos"] == 2
    assert paginas(db) == [("a", 1, "a1", "original"), ("a", 2, "a2", "original"), ("b", 1, "b1", "ocr")]
    assert db.execute("SELECT DISTINCT stage, pii_status FROM ingest.documents").fetchall() == [
        ("normalized", "pending")]
    assert pendientes(db, DERECHOS_CONFIRMADOS) == []


def test_vuelve_a_extraer_si_el_ocr_llego_despues(db):
    registrar(db, "a")
    objetos = {("originals", "a.pdf"): pdf("poco")}
    procesar(db, FakeMinio(objetos), S, pendientes(db, DERECHOS_CONFIRMADOS))
    objetos["normalized", "a/ocr.pdf"] = pdf("texto completo")
    db.execute("UPDATE ingest.documents SET ocr_status = 'done'")
    procesar(db, FakeMinio(objetos), S, pendientes(db, DERECHOS_CONFIRMADOS))
    assert paginas(db) == [("a", 1, "texto completo", "ocr")]
    assert pendientes(db, DERECHOS_CONFIRMADOS) == []


def test_forzar_reemplaza_sin_dejar_paginas_viejas(db):
    registrar(db, "a")
    procesar(db, FakeMinio({("originals", "a.pdf"): pdf("a1", "a2")}), S, pendientes(db, DERECHOS_CONFIRMADOS))
    procesar(db, FakeMinio({("originals", "a.pdf"): pdf("nuevo")}), S,
             pendientes(db, DERECHOS_CONFIRMADOS, force=True))
    assert paginas(db) == [("a", 1, "nuevo", "original")]


def test_sin_texto_o_danado_no_se_guarda_ni_detiene_el_resto(db):
    for sha in "abc":
        registrar(db, sha)
    client = FakeMinio({("originals", "a.pdf"): b"no es un pdf", ("originals", "b.pdf"): pdf("", ""),
                        ("originals", "c.pdf"): pdf("c1")})
    assert procesar(db, client, S, pendientes(db, DERECHOS_CONFIRMADOS)) == {
        "extraidos": 1, "sin texto": 1, "con error": 1}
    assert paginas(db) == [("c", 1, "c1", "original")]
    assert db.execute("SELECT stage FROM ingest.documents ORDER BY sha256").fetchall() == [
        ("original",), ("original",), ("normalized",)]


def test_solo_toma_fuentes_con_derechos_confirmados(db):
    for sha, derechos in [("a", "open_access"), ("b", "personal_use"), ("c", "unreviewed"), ("d", "licensed")]:
        registrar(db, sha, derechos)
    assert [d[1] for d in pendientes(db, DERECHOS_CONFIRMADOS)] == ["a", "d"]
