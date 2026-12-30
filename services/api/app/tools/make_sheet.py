"""Crea hojas clinicas en PDF, sin diagnostico, a partir de los casos inventados. Sirven para probar la carga.

    docker compose exec api python -m app.tools.make_sheet
"""
import argparse
import json
import textwrap
from pathlib import Path

UNICOS = (("motivo_consulta", "Motivo de consulta"), ("sintomas", "Síntomas"), ("evolucion", "Evolución"),
          ("antecedentes", "Antecedentes"), ("antecedentes_familiares", "Antecedentes familiares"),
          ("alergias", "Alergias"), ("medicacion", "Medicación"))
OJOS = (("agudeza_visual", "Agudeza visual"), ("presion_intraocular_mmHg", "Presión intraocular (mmHg)"),
        ("excavacion_papilar", "Excavación papilar"), ("segmento_anterior", "Segmento anterior"),
        ("fondo_de_ojo", "Fondo de ojo"))
SEXO = {"F": "Femenino", "M": "Masculino", "otro": "Otro", "desconocido": "No consta"}


def lineas_de(caso: dict) -> list[str]:
    e = caso["examen"]
    lineas = ["Caso inventado, sin datos de una persona real", f"Edad: {caso['edad_rango']} años", f"Sexo: {SEXO[caso['sexo']]}"]
    for campo, nombre in UNICOS:
        if v := caso.get(campo):
            lineas.append(f"{nombre}: {'; '.join(v) if isinstance(v, list) else v}")
    lineas.append("Examen")
    for campo, nombre in OJOS:
        lineas += [f"{nombre} {ojo}: {v}" for ojo in ("OD", "OI") if (v := (e.get(campo) or {}).get(ojo)) is not None]
    if e.get("gonioscopia"):
        lineas.append(f"Gonioscopia: {e['gonioscopia']}")
    if caso.get("estudios"):
        lineas.append(f"Estudios: {'; '.join(caso['estudios'])}")
    return lineas


def crear_pdf(lineas: list[str], titulo: str = "Hoja clínica") -> bytes:
    """PDF minimo, solo con texto: evita agregar una dependencia."""
    renglones = [x for linea in lineas for x in textwrap.wrap(linea, 88) or [""]]
    paginas = [renglones[i:i + 44] for i in range(0, len(renglones), 44)] or [[]]

    def cadena(t: str) -> bytes:
        return b"(" + t.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"

    objetos = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Count %d /Kids [%s] >>" % (
                   len(paginas), b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(paginas)))),
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for i, p in enumerate(paginas):
        texto = b"BT /F1 16 Tf 56 790 Td %s Tj /F1 11 Tf 0 -30 Td 16 TL " % cadena(titulo)
        texto += b" ".join(cadena(x) + b" Tj T*" for x in p) + b" ET"
        objetos += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
                    b"/Contents %d 0 R >>" % (5 + 2 * i), b"<< /Length %d >>\nstream\n%s\nendstream" % (len(texto), texto)]
    salida, posiciones = b"%PDF-1.4\n", []
    for n, o in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (n, o)
    tabla = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    return salida + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, tabla)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--casos", type=Path, default=Path("/data/synthetic/casos"))
    p.add_argument("--salida", type=Path, default=Path("/reports/hojas"))
    a = p.parse_args()
    a.salida.mkdir(parents=True, exist_ok=True)
    rutas = sorted(a.casos.glob("*.json"))
    for i, r in enumerate(rutas, 1):  # sin el id del caso: su diagnostico esta en el repositorio
        (a.salida / f"hoja-{i:02d}.pdf").write_bytes(crear_pdf(lineas_de(json.loads(r.read_text(encoding="utf-8")))))
    print(f"{len(rutas)} hojas en {a.salida}")


if __name__ == "__main__":
    main()
