import csv
import hashlib
import json
import sys
import urllib.parse

import pytest

from app.ingest.register import RULES_PATH, classify, load_open_access
from app.tools import fetch_case_reports as f

PDF = b"%PDF-1.4 ficticio"


def meta(**cambios):
    md5 = hashlib.md5(PDF).hexdigest()
    return {"title": "Glaucoma: <i>a</i> case", "doi": "10.0/x", "citation": "Cita", "is_retracted": False,
            "license_code": "CC BY",
            "pdf_url": f"s3://pmc-oa-opendata/PMC1.2/PMC1.2.pdf?md5={md5}"} | cambios


def fake_http(metadata, pdf=PDF):
    def get(url, *_, **__):
        if url.startswith(f.ESEARCH):
            return json.dumps({"esearchresult": {"idlist": ["1"] if "glaucoma" in url else []}}).encode()
        if "list-type" in url:
            return (b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Prefix>PMC1.</Prefix>'
                    b"<CommonPrefixes><Prefix>PMC1.1/</Prefix></CommonPrefixes>"
                    b"<CommonPrefixes><Prefix>PMC1.2/</Prefix></CommonPrefixes></ListBucketResult>")
        if "/metadata/" in url:
            assert url.endswith("PMC1.2.json")
            return json.dumps(metadata).encode()
        return pdf
    return get


def run(monkeypatch, out, metadata, *extra, pdf=PDF):
    monkeypatch.setattr(f, "http_get", fake_http(metadata, pdf))
    monkeypatch.setattr(f.time, "sleep", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out), *extra])
    f.main()


def test_descarga_registra_y_no_repite(monkeypatch, tmp_path):
    out = tmp_path / "Diagnostics"
    run(monkeypatch, out, meta())
    run(monkeypatch, out, meta())
    rows = list(csv.DictReader((out / "manifest.csv").open(encoding="utf-8-sig")))
    assert len(rows) == 1 and rows[0]["licencia"] == "CC BY"
    assert (out / rows[0]["archivo"]).read_bytes() == PDF
    assert load_open_access(tmp_path) == {hashlib.sha256(PDF).hexdigest()}


def test_dry_run_no_escribe(monkeypatch, tmp_path):
    run(monkeypatch, tmp_path / "D", meta(), "--dry-run")
    assert not (tmp_path / "D").exists()


@pytest.mark.parametrize("cambios", [
    {"license_code": "CC BY-NC"}, {"license_code": "TDM"}, {"license_code": None},
    {"is_retracted": True}, {"pdf_url": None},
])
def test_descarta_lo_no_permitido(monkeypatch, tmp_path, cambios):
    run(monkeypatch, tmp_path, meta(**cambios))
    assert not list(tmp_path.glob("*.pdf"))


def test_pdf_alterado_no_se_guarda(monkeypatch, tmp_path):
    with pytest.raises(SystemExit):
        run(monkeypatch, tmp_path, meta(), pdf=b"%PDF alterado")
    assert not list(tmp_path.glob("*.pdf"))


def test_busqueda_filtra_licencia():
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(f.search_url("glaucoma[Title]", 5)).query)["term"][0]
    # Sintaxis comprobada contra ESearch: con cc_by[Filter] devuelve 0 resultados.
    assert '"open access"[filter]' in q and '"cc by license"[filter]' in q


def test_clasificacion_de_diagnostics():
    cfg = json.loads(RULES_PATH.read_text(encoding="utf-8-sig"))
    r = classify("Diagnostics/glaucoma_PMC1.pdf", cfg)
    assert (r["source_kind"], r["doc_profile"], r["rights_status"]) == ("bibliography", "case_report", "unreviewed")
    assert classify("PNUME.pdf", cfg)["source_kind"] == "formulary"
