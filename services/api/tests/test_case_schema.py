import copy
import json

import pytest
from pydantic import ValidationError

from app.cases.schema import CasoConfirmado


@pytest.fixture
def caso(synthetic_dir) -> dict:
    return json.loads((synthetic_dir / "casos/CASO-SYN-0001.json").read_text(encoding="utf-8"))


def test_todos_los_casos_sinteticos_son_validos(synthetic_dir):
    files = sorted((synthetic_dir / "casos").glob("*.json"))
    assert files
    ids = [CasoConfirmado.model_validate_json(f.read_bytes()).id for f in files]
    assert ids == [f.stem for f in files]


@pytest.mark.parametrize("campo", ["diagnostico_confirmado", "diagnostico_ojo", "forma_confirmacion", "synthetic"])
def test_campos_obligatorios(caso, campo):
    del caso[campo]
    with pytest.raises(ValidationError):
        CasoConfirmado.model_validate(caso)


@pytest.mark.parametrize("cambio", [
    {"synthetic": False},
    {"synthetic": 1},
    {"id": "HC-12345"},
    {"diagnostico_confirmado": "   "},
    {"edad_rango": "64"},
    {"edad_rango": "64-64"},
    {"nombre": "Paciente Ejemplo"},
    {"examen": {"presion_intraocular_mmHg": {"OD": -1}}},
    {"examen": {"excavacion_papilar": {"OI": 1.2}}},
    {"imagenes": [{"archivo": "../x.png", "modalidad": "oct", "ojo": "OD"}]},
    {"imagenes": [{"archivo": "C:/x.png", "modalidad": "oct", "ojo": "OD"}]},
    {"imagenes": [{"archivo": "x.png", "modalidad": "oct"}]},
    {"imagenes": [{"archivo": "x.png", "modalidad": "radiografia", "ojo": "OD"}]},
])
def test_rechaza_datos_no_validos(caso, cambio):
    with pytest.raises(ValidationError):
        CasoConfirmado.model_validate({**caso, **cambio})


def test_admite_imagen_y_conserva_los_datos_ausentes(caso):
    caso["imagenes"] = [{"archivo": "imagenes/x.png", "modalidad": "fondo_de_ojo", "ojo": "OI"}]
    c = CasoConfirmado.model_validate(caso)
    assert c.imagenes[0].calidad == "no_evaluada"
    assert c.examen.fondo_de_ojo is None


def test_huella_ignora_el_id_y_detecta_cambios(caso):
    otro = copy.deepcopy(caso)
    otro["id"] = "CASO-SYN-9999"
    a, b = CasoConfirmado.model_validate(caso), CasoConfirmado.model_validate(otro)
    assert a.contenido_sha256() == b.contenido_sha256()
    otro["sexo"] = "M"
    assert CasoConfirmado.model_validate(otro).contenido_sha256() != a.contenido_sha256()
