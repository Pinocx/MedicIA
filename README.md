# Medic IA

Plataforma de apoyo al diagnóstico y la gestión de conocimiento médico. El producto está pensado para oftalmología y dermatología, con supervisión profesional, trazabilidad de fuentes y controles de privacidad. **Este repositorio contiene un MVP técnico de ingesta local; todavía no es una aplicación clínica ni está listo para uso con pacientes.**

## Estado actual

Implementado en el repositorio:

- API local con FastAPI, documentación OpenAPI y endpoints de salud.
- PostgreSQL con pgvector y esquema inicial para registrar documentos de ingesta.
- MinIO local con buckets para originales y documentos normalizados.
- Herramienta para inventariar PDFs (páginas, capa de texto, idioma aproximado y SHA-256).
- Comando para registrar PDFs originales por SHA-256 y subirlos a MinIO.
- Comando OCR local para PDFs sin capa de texto o con capa parcial.
- Fixtures sintéticos para desarrollo.

No están implementados aún los usuarios, autenticación, permisos, aislamiento multi-tenant, flujos de pacientes o encuentros, conectores EHR/FHIR, interfaz clínica, indexación/vectorización RAG, gateway de modelos ni análisis de imágenes. Los requisitos del PRD, arquitectura, especialidades y pruebas de aceptación describen el destino del producto y no deben interpretarse como funciones disponibles hoy.

La decisión técnica vigente para el MVP es Python/FastAPI (ADR-0001 de `docs/adr/`). Los documentos de producto conservan la visión de plataforma integrada; donde mencionan Symfony, debe leerse como una propuesta anterior pendiente de revisión, no como una dependencia del runtime actual.

## Requisitos

- Docker Desktop con Docker Compose.
- Para ejecutar la API y el pipeline, el entorno Docker construye Python 3.12, PostgreSQL 16/pgvector, MinIO, Tesseract y OCRmyPDF.

## Arranque local

En PowerShell, desde la raíz del repositorio:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

La configuración de ejemplo es solo para desarrollo local. No expongas estos servicios a una red pública.

## Verificación

```powershell
curl.exe http://localhost:8000/health/live
curl.exe http://localhost:8000/health/ready
```

`/health/ready` devuelve 503 si PostgreSQL, MinIO o sus buckets todavía no están listos. La API interactiva está en <http://localhost:8000/docs> y la consola MinIO en <http://localhost:9001>.

## Pipeline local de PDFs

Coloca únicamente documentos de bibliografía autorizados en `data/incoming_originals/`. Esa carpeta está ignorada por Git. No coloques historias clínicas reales: el proyecto admite solamente registros clínicos sintéticos.

Ejecuta los pasos en este orden:

```powershell
# 1. Inventariar PDFs y generar el CSV que consume el paso de OCR
docker compose exec api python -m app.tools.inventory_pdfs --out /reports/inventory.csv

# 2. Revisar la clasificación y el registro previsto sin subir archivos
docker compose exec api python -m app.ingest.register --dry-run

# 3. Registrar originales en MinIO y en ingest.documents
docker compose exec api python -m app.ingest.register

# 4. Revisar qué PDFs recibirían OCR
docker compose exec api python -m app.ingest.ocr --dry-run

# 5. Ejecutar OCR local
docker compose exec api python -m app.ingest.ocr --jobs 4
```

El inventario queda en `reports/inventory.csv`, también ignorado por Git. Los originales se guardan en `originals` y el OCR en `normalized/<sha256>/ocr.pdf`. El OCR no extrae texto para RAG ni crea embeddings: la normalización e indexación siguen pendientes. Revisa las reglas en `services/api/app/ingest/source_rules.json`; la clasificación de perfil se basa en coincidencias de ruta y los derechos de cada fuente deben verificarse antes de usarla.

## Tests

Desde la carpeta del servicio API, en un entorno Python local:

```powershell
Set-Location services/api
python -m pip install -r requirements-dev.txt
python -m pytest
```

Los tests actuales son básicos y cubren salud de la API. No prueban el pipeline OCR ni controles de seguridad clínica, autorización o aislamiento multi-tenant.

## Detener servicios

```powershell
docker compose down       # conserva los volúmenes
docker compose down -v    # elimina los volúmenes locales de PostgreSQL y MinIO
```

## Documentación

- `docs/PRD.md`: visión y requisitos de producto.
- `docs/implementation/roadmap.md`: etapas de entrega y estado actual.
- `docs/backlog.md`: trabajo pendiente y prioridades.
- `docs/adr/`: decisiones técnicas vigentes del MVP.
- `docs/architecture/` y `docs/specialties/`: arquitectura y flujos objetivo, sujetos a validación e implementación.
- `docs/acceptance-tests.md`: criterios objetivo; no implica que ya estén automatizados.
