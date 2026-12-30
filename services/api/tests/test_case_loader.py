import json
import sys

import pytest

from app.cases import load
from app.cases.load import CasoRechazado, cargar, leer_caso
from app.migrate import apply_migrations


@pytest.fixture
def base(synthetic_dir) -> dict:
    return json.loads((synthetic_dir / "casos/CASO-SYN-0001.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def escribir(carpeta, caso, nombre=None):
    path = carpeta / f"{nombre or caso['id']}.json"
    path.write_text(json.dumps(caso, ensure_ascii=False), encoding="utf-8")
    return path


def contar(conn) -> int:
    return conn.execute("SELECT count(*) FROM clinical.cases").fetchone()[0]


@pytest.mark.parametrize("cambio, motivo", [
    ({"diagnostico_confirmado": None}, "diagnostico_confirmado"),
    ({"diagnostico_confirmado": " "}, "diagnostico_confirmado"),
    ({"forma_confirmacion": None}, "forma_confirmacion"),
    ({"synthetic": False}, "synthetic"),
    ({"motivo_consulta": "Paciente: Juan Ejemplo"}, "datos personales"),
    ({"antecedentes": ["escribir a x@example.invalid"]}, "datos personales"),
    ({"examen": {"gonioscopia": "vista el 01/01/1900"}}, "datos personales"),
])
def test_rechaza_casos_no_admitidos(tmp_path, base, cambio, motivo):
    with pytest.raises(CasoRechazado, match=motivo):
        leer_caso(escribir(tmp_path, base | cambio))


def test_rechaza_sin_diagnostico_json_roto_e_id_distinto(tmp_path, base):
    with pytest.raises(CasoRechazado, match="id"):
        leer_caso(escribir(tmp_path, base, "CASO-SYN-0099"))
    del base["diagnostico_confirmado"]
    with pytest.raises(CasoRechazado, match="diagnostico_confirmado"):
        leer_caso(escribir(tmp_path, base))
    roto = tmp_path / "CASO-SYN-0098.json"
    roto.write_text("{", encoding="utf-8")
    with pytest.raises(CasoRechazado, match="formato"):
        leer_caso(roto)


def test_el_rechazo_no_muestra_valores(tmp_path, base):
    base |= {"Juan Secreto": "x", "sexo": "Juan Secreto", "plan": "Sr. Secreto"}
    with pytest.raises(CasoRechazado) as exc:
        leer_caso(escribir(tmp_path, base))
    assert "Secreto" not in str(exc.value)
    del base["Juan Secreto"]
    base["sexo"] = "F"
    with pytest.raises(CasoRechazado, match="datos personales") as exc:
        leer_caso(escribir(tmp_path, base))
    assert "Secreto" not in str(exc.value)


def test_carga_el_conjunto_y_es_repetible(db, synthetic_dir):
    root = synthetic_dir / "casos"
    n = len(list(root.glob("*.json")))
    assert cargar(db, root, dry_run=True)["nuevo"] == n
    assert contar(db) == 0
    subidas = []
    assert cargar(db, root, subir=subidas.append) == {"nuevo": n, "actualizado": 0, "sin cambios": 0, "rechazado": 0}
    assert len(subidas) == db.execute("SELECT count(*) FROM clinical.case_images").fetchone()[0] == 3
    assert cargar(db, root, subir=subidas.append)["sin cambios"] == n and len(subidas) == 3
    db.rollback()  # lo cargado ya estaba confirmado
    fila = db.execute("SELECT is_synthetic, pii_status, confirmed_diagnosis, data->>'id' FROM clinical.cases "
                      "WHERE external_id = 'CASO-SYN-0001'").fetchone()
    assert fila == (True, "clean", "Glaucoma primario de ángulo abierto", "CASO-SYN-0001")


def test_un_rechazo_no_impide_cargar_el_resto(db, tmp_path, base):
    escribir(tmp_path, base | {"synthetic": False})
    escribir(tmp_path, base | {"id": "CASO-SYN-0002"})
    escribir(tmp_path, base | {"id": "CASO-SYN-0003"})  # mismo contenido que el 0002
    esperado = {"nuevo": 1, "actualizado": 0, "sin cambios": 0, "rechazado": 2}
    assert cargar(db, tmp_path, dry_run=True) == esperado
    assert cargar(db, tmp_path) == esperado
    assert db.execute("SELECT external_id FROM clinical.cases").fetchall() == [("CASO-SYN-0002",)]


def test_un_caso_modificado_solo_se_reemplaza_con_update(db, tmp_path, base):
    escribir(tmp_path, base)
    cargar(db, tmp_path)
    escribir(tmp_path, base | {"sexo": "M"})
    assert cargar(db, tmp_path)["rechazado"] == 1
    assert db.execute("SELECT sex FROM clinical.cases").fetchone() == ("F",)
    assert cargar(db, tmp_path, update=True)["actualizado"] == 1
    assert db.execute("SELECT sex, data->>'sexo' FROM clinical.cases").fetchall() == [("M", "M")]


def test_main_termina_con_error_si_no_hay_casos(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        load.main()
    assert exc.value.code
