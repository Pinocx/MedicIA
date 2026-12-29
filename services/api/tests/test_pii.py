import pytest

from app.privacy.pii import detectar, detectar_en_datos


def test_detecta_el_ejemplo_con_datos_falsos(synthetic_dir):
    texto = (synthetic_dir / "pii_negative_tests/historia_con_pii_falsa.txt").read_text(encoding="utf-8")
    assert {"nombre", "documento", "numero_largo", "correo", "direccion", "fecha"} <= set(detectar(texto))


@pytest.mark.parametrize("texto, tipo", [
    ("Contacto: ficticio@example.invalid", "correo"),
    ("Ver www.example.invalid/caso", "url"),
    ("Tel. +00 000-000-000", "numero_largo"),
    ("DNI 00000000", "documento"),
    ("HC n.º 1234", "documento"),
    ("Operado el 01/02/1900", "fecha"),
    ("Operado el 1900-02-01", "fecha"),
    ("Operado el 1 de febrero de 1900", "fecha"),
    ("Vive en calle Inventada 123", "direccion"),
    ("Vive en Av. Inventada", "direccion"),
    ("Paciente Juan Ejemplo con dolor", "nombre"),
    ("Remitida por la Dra. Ejemplo", "nombre"),
    ("Pa\u200bciente: Ejemplo", "nombre"),
])
def test_detecta_cada_tipo(texto, tipo):
    assert tipo in detectar(texto)


@pytest.mark.parametrize("texto", [
    "AV. OD 20/40, OI 20/25",
    "Presión intraocular 26/24 mmHg; control en 6-8 semanas",
    "Campimetría 24-2 con desviación media de -6.5 dB",
    "Paciente con diabetes tipo 2 de 12 años de evolución",
    "Grosor macular central de 312 micras",
])
def test_no_confunde_datos_clinicos(texto):
    assert detectar(texto) == []


def test_recorre_todo_y_no_muestra_el_contenido():
    datos = {"plan": "Control", "examen": {"notas": ["ok", "correo x@example.invalid"]}}
    assert detectar_en_datos(datos) == ["examen.notas[1]: correo"]
