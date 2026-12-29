"""Cobertura del conjunto de casos sinteticos (MIA-09)."""
import json
from collections import Counter

import pytest

from app.cases.schema import CasoConfirmado
from app.privacy.pii import detectar_en_datos

INICIALES = {"glaucoma", "retinopatia_diabetica", "dmae"}


@pytest.fixture
def entradas(synthetic_dir) -> list[dict]:
    manifest = json.loads((synthetic_dir / "manifest.json").read_text(encoding="utf-8"))
    return [f for f in manifest["files"] if f["path"].startswith("casos/")]


@pytest.fixture
def casos(synthetic_dir, entradas) -> list[CasoConfirmado]:
    return [CasoConfirmado.model_validate_json((synthetic_dir / e["path"]).read_bytes()) for e in entradas]


def test_el_manifiesto_lista_todos_los_casos_una_vez(synthetic_dir, entradas):
    assert sorted(e["path"] for e in entradas) == sorted(
        f"casos/{p.name}" for p in (synthetic_dir / "casos").glob("*.json"))


def test_cubre_condiciones_normales_y_dudosos(entradas):
    tipicos = Counter(e["condicion"] for e in entradas if e["tipo"] == "tipico")
    assert set(tipicos) == INICIALES and min(tipicos.values()) >= 3
    assert sum(e["tipo"] == "normal" for e in entradas) >= 3
    dudosos = [e for e in entradas if e["tipo"] == "dudoso"]
    assert INICIALES <= {e["confunde_con"] for e in dudosos}
    assert all(e["condicion"] != e["confunde_con"] for e in dudosos)
    assert {e["tipo"] for e in entradas} == {"tipico", "normal", "dudoso"}


def test_casos_variados_sin_duplicados_ni_datos_personales(casos):
    assert len({c.contenido_sha256() for c in casos}) == len(casos)
    assert {c.diagnostico_ojo for c in casos} == {"OD", "OI", "ambos"}
    assert {"F", "M", "desconocido"} <= {c.sexo.value for c in casos}
    assert len({c.edad_rango for c in casos}) >= 5
    # Alguno debe tener datos ausentes, como ocurre en la practica.
    assert any(c.examen.presion_intraocular_mmHg is None for c in casos)
    for c in casos:
        assert detectar_en_datos(c.model_dump(mode="json")) == [], c.id
