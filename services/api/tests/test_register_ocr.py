import csv
import json
import subprocess
from types import SimpleNamespace

import pytest
from minio.error import S3Error
from PIL import Image, ImageDraw, ImageFont

from app.ingest import ocr
from app.ingest.extract import leer_paginas
from app.ingest.register import RULES_PATH, classify, registrar
from app.migrate import apply_migrations
from app.tools.inventory_pdfs import sha256_of

S = SimpleNamespace(minio_bucket_originals="originals", minio_bucket_normalized="normalized")
REGLAS = json.loads(RULES_PATH.read_text(encoding="utf-8-sig"))


class FakeMinio:
    def __init__(self, falla=()):
        self.objetos, self.falla = {}, falla

    def stat_object(self, bucket, key):
        if (bucket, key) not in self.objetos:
            raise S3Error(None, "NoSuchKey", "", "", "", "")

    def fput_object(self, bucket, key, path, content_type):
        with open(path, "rb") as f:
            contenido = f.read()
        if contenido in self.falla:
            raise OSError("MinIO cerrado")
        self.objetos[bucket, key] = contenido


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def crear(root, **archivos):
    for ruta, contenido in archivos.items():
        p = root / ruta.replace("__", "/")
        p = p.with_name(p.name + ".pdf")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(contenido)


def documentos(conn, columnas="source_path"):
    return conn.execute(f"SELECT {columnas} FROM ingest.documents ORDER BY source_path").fetchall()


# --- Registro ---

def test_registra_una_vez_y_guarda_el_original_por_su_huella(db, tmp_path):
    crear(tmp_path, Libro=b"uno", copia__Libro=b"uno", Otro=b"dos")
    client = FakeMinio()
    assert registrar(db, client, S, tmp_path, REGLAS) == {"nuevos": 2, "existentes": 1, "con error": 0}
    assert len(documentos(db)) == 2
    sha = sha256_of(tmp_path / "Otro.pdf")
    assert client.objetos["originals", f"{sha}.pdf"] == b"dos"
    assert documentos(db, "sha256, original_object_key, size_bytes, is_synthetic, stage, pii_status")[-1] == (
        sha, f"{sha}.pdf", 3, False, "original", "pending")
    assert registrar(db, client, S, tmp_path, REGLAS) == {"nuevos": 0, "existentes": 3, "con error": 0}


def test_dry_run_no_escribe_nada(db, tmp_path):
    crear(tmp_path, A=b"uno", B=b"uno")
    client = FakeMinio()
    assert registrar(db, client, S, tmp_path, REGLAS, dry_run=True)["nuevos"] == 1
    assert client.objetos == {} and documentos(db) == []


def test_un_fallo_no_detiene_el_resto_ni_deja_registro(db, tmp_path):
    crear(tmp_path, A=b"malo", B=b"bueno")
    assert registrar(db, FakeMinio(falla=[b"malo"]), S, tmp_path, REGLAS) == {
        "nuevos": 1, "existentes": 0, "con error": 1}
    assert documentos(db) == [("B.pdf",)]
    assert registrar(db, FakeMinio(), S, tmp_path, REGLAS)["nuevos"] == 1  # al repetir se recupera


def test_derechos_abiertos_solo_con_licencia_comprobada(db, tmp_path):
    crear(tmp_path, Diagnostics__a=b"a", Diagnostics__b=b"b", Diagnostics__c=b"c", Libro=b"d")
    with (tmp_path / "Diagnostics" / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sha256", "licencia"])
        w.writerow([sha256_of(tmp_path / "Diagnostics" / "a.pdf"), "CC BY"])
        w.writerow([sha256_of(tmp_path / "Diagnostics" / "b.pdf"), "CC BY-NC"])
    registrar(db, FakeMinio(), S, tmp_path, REGLAS)
    assert documentos(db, "rights_status, doc_profile") == [
        ("open_access", "case_report"), ("unreviewed", "case_report"), ("unreviewed", "case_report"),
        ("personal_use", "textbook")]


def test_repetir_reclasifica_pero_conserva_los_derechos_revisados(db, tmp_path):
    crear(tmp_path, Libro=b"d")
    registrar(db, FakeMinio(), S, tmp_path, REGLAS)
    db.execute("UPDATE ingest.documents SET rights_status = 'licensed'")
    nuevas = {"default": REGLAS["default"], "rules": [{"match": "libro", "doc_profile": "guideline"}]}
    registrar(db, FakeMinio(), S, tmp_path, nuevas)
    assert documentos(db, "doc_profile, rights_status") == [("guideline", "licensed")]


def test_clasificacion():
    assert classify("PNUME 2020.pdf", REGLAS)["source_kind"] == "formulary"
    assert classify("Un ATLAS.pdf", REGLAS)["doc_profile"] == "atlas"
    assert classify("Cualquiera.pdf", REGLAS) == REGLAS["default"]
    with pytest.raises(ValueError):
        classify("x.pdf", {"default": {"source_kind": "clinical_record"}, "rules": []})


# --- OCR ---

def fila(root, nombre, capa):
    return {"sha256": sha256_of(root / f"{nombre}.pdf"), "path": f"{nombre}.pdf", "pages": "1", "text_layer": capa}


@pytest.fixture
def biblioteca(db, tmp_path):
    crear(tmp_path, a_texto=b"a", b_escaneado=b"b", c_parcial=b"c")
    registrar(db, FakeMinio(), S, tmp_path, REGLAS)
    return [fila(tmp_path, "a_texto", "yes"), fila(tmp_path, "b_escaneado", "none"),
            fila(tmp_path, "c_parcial", "partial")]


@pytest.fixture
def ocr_falso(monkeypatch):
    hechos = []

    def falso(origen, destino, jobs):
        hechos.append(origen.name)
        destino.write_bytes(b"ocr de " + origen.read_bytes())

    monkeypatch.setattr(ocr, "ejecutar_ocr", falso)
    return hechos


def estados(conn):
    return [e for e, in documentos(conn, "ocr_status")]


def test_la_base_refleja_el_ocr(db, tmp_path, biblioteca, ocr_falso):
    client = FakeMinio()
    assert estados(db) == ["unknown"] * 3
    assert ocr.procesar(db, client, S, biblioteca, tmp_path)["procesados"] == 2
    assert estados(db) == ["not_needed", "done", "done"]
    assert ocr_falso == ["b_escaneado.pdf", "c_parcial.pdf"]
    assert client.objetos["normalized", f"{biblioteca[1]['sha256']}/ocr.pdf"] == b"ocr de b"
    assert ocr.procesar(db, client, S, biblioteca, tmp_path)["ya existian"] == 2 and len(ocr_falso) == 2


def test_un_fallo_de_ocr_queda_marcado_y_se_reintenta(db, tmp_path, biblioteca, ocr_falso, monkeypatch):
    normal = ocr.ejecutar_ocr

    def falla(origen, destino, jobs):
        if origen.name.startswith("b_"):
            raise subprocess.CalledProcessError(2, "ocrmypdf")
        normal(origen, destino, jobs)

    client = FakeMinio()
    monkeypatch.setattr(ocr, "ejecutar_ocr", falla)
    total = ocr.procesar(db, client, S, biblioteca, tmp_path)
    assert (total["procesados"], total["con error"]) == (1, 1)
    assert estados(db) == ["not_needed", "failed", "done"] and len(client.objetos) == 1
    monkeypatch.setattr(ocr, "ejecutar_ocr", normal)
    ocr.procesar(db, client, S, biblioteca, tmp_path)
    assert estados(db) == ["not_needed", "done", "done"]


def test_ocr_en_dry_run_o_sin_registrar_no_escribe(db, tmp_path, biblioteca, ocr_falso):
    client = FakeMinio()
    ocr.procesar(db, client, S, biblioteca, tmp_path, dry_run=True)
    assert estados(db) == ["unknown"] * 3
    crear(tmp_path, nuevo=b"n")
    assert ocr.procesar(db, client, S, [fila(tmp_path, "nuevo", "none")], tmp_path)["sin registrar"] == 1
    assert client.objetos == {} and ocr_falso == []


def test_ocr_real_de_una_pagina_escaneada(tmp_path):
    img = Image.new("RGB", (1240, 700), "white")
    ImageDraw.Draw(img).text((100, 250), "GLAUCOMA AGUDO", fill="black", font=ImageFont.load_default(size=100))
    img.save(tmp_path / "e.pdf", resolution=150)
    assert leer_paginas(tmp_path / "e.pdf") == [""]
    ocr.ejecutar_ocr(tmp_path / "e.pdf", tmp_path / "s.pdf", 1)
    assert "GLAUCOMA AGUDO" in leer_paginas(tmp_path / "s.pdf")[0]
