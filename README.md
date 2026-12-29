# Medic IA

Medic IA asiste al oftalmólogo en el diagnóstico. A partir de los datos clínicos y las imágenes del paciente, propone diagnósticos diferenciales preliminares, apoyados en casos anteriores anonimizados con diagnóstico confirmado y en bibliografía citada. **El médico siempre revisa y decide.**

> **En desarrollo.** Hoy el repositorio solo contiene la ingesta local de bibliografía. No es una aplicación clínica ni está lista para usarse con pacientes.

## Estado actual

| Parte del objetivo | Estado |
|---|---|
| Bibliografía | Inventario, registro y OCR de PDF; falta extraer el texto, indexarlo y buscar |
| Casos anteriores | Un ejemplo sintético; faltan el cargador y la búsqueda de casos similares |
| Imágenes | Pendiente |
| Diagnósticos diferenciales y gateway de IA | Pendiente |
| Interfaz y revisión médica | Pendiente |

La infraestructura local ya incluye una API FastAPI con endpoints de salud, PostgreSQL con pgvector y MinIO. El plan completo está en `docs/implementation/roadmap.md`.

## Requisitos

Docker Desktop con Docker Compose. La imagen de la API incluye Python 3.12, Tesseract y OCRmyPDF.

## Arranque local

En PowerShell, desde la raíz del repositorio:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

Cambia las contraseñas en `.env`. No expongas estos servicios a una red pública ni subas `.env` al repositorio.

## Verificación

```powershell
curl.exe http://localhost:8000/health/live
curl.exe http://localhost:8000/health/ready
```

`/health/ready` devuelve 503 si PostgreSQL, MinIO o sus buckets todavía no están listos. La API interactiva está en <http://localhost:8000/docs> y la consola MinIO en <http://localhost:9001>.

## Ingesta de bibliografía

Coloca solo bibliografía autorizada en `data/incoming_originals/`, que está ignorada por Git. No coloques historias clínicas ni imágenes de pacientes.

```powershell
# 1. Inventariar PDFs y generar el CSV que consume el OCR
docker compose exec api python -m app.tools.inventory_pdfs --out /reports/inventory.csv

# 2. Revisar el registro previsto sin subir archivos
docker compose exec api python -m app.ingest.register --dry-run

# 3. Registrar originales en MinIO y en ingest.documents
docker compose exec api python -m app.ingest.register

# 4. Revisar qué PDFs recibirían OCR
docker compose exec api python -m app.ingest.ocr --dry-run

# 5. Ejecutar el OCR local
docker compose exec api python -m app.ingest.ocr --jobs 4
```

Los originales se guardan en `originals` y el OCR en `normalized/<sha256>/ocr.pdf`. Las reglas de clasificación están en `services/api/app/ingest/source_rules.json`; los derechos de cada fuente deben verificarse por separado.

### Si la base se creó antes de añadir `doc_profile`

`db/init/` solo se ejecuta con una base vacía. Actualiza una base existente sin perder datos:

```powershell
docker compose exec postgres psql -U medic -d medic_ia -c "ALTER TABLE ingest.documents ADD COLUMN IF NOT EXISTS doc_profile text NOT NULL DEFAULT 'textbook' CHECK (doc_profile IN ('textbook','chapter','guideline','slides','atlas','formulary'));"
```

## Tests

```powershell
Set-Location services/api
python -m pip install -r requirements-dev.txt
python -m pytest
```

Solo cubren la salud de la API; faltan los del registro y el OCR.

## Detener servicios

```powershell
docker compose down       # conserva los volúmenes
docker compose down -v    # elimina los datos locales de PostgreSQL y MinIO
```

## Documentación

- `docs/OBJETIVO.md`: objetivo único; prevalece sobre los demás documentos.
- `docs/PRD.md`: requisitos.
- `docs/implementation/roadmap.md` y `docs/backlog.md`: etapas y tareas.
- `docs/adr/`: decisiones vigentes.
- `docs/architecture/` y `docs/specialties/ophthalmology.md`: diseño técnico y clínico.
- `docs/acceptance-tests.md`: criterios de aceptación.
- `docs/futuro/`: ideas archivadas, no vigentes.
