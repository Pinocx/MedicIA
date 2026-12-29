# ADR-0001: MVP en Python (FastAPI); Symfony como migracion posterior

- Estado: Aceptado
- Fecha: 2026-12-11

## Contexto
El MVP exige costo cero, desarrollo por copiar/pegar en VS Code y solo datos
sinteticos. El pipeline de ingesta, embeddings y el gateway multi-proveedor
tienen mejor ecosistema en Python.

## Decision
MVP en Python + FastAPI. La capa de interfaz/administracion podra migrarse a
Symfony despues, consumiendo la API y manteniendo los contratos (OpenAPI).

## Consecuencias
- Contratos HTTP estables y documentados desde el inicio.
- Cualquier cambio de stack, de `CLINICAL_DATA_MODE` o de dimensión de embeddings requiere un ADR nuevo.
- Postgres + pgvector y MinIO son independientes del lenguaje, asi que no cambian con la migracion.

## Estado en el repositorio
La API FastAPI actual expone endpoints de salud y raíz. El entorno Compose incluye PostgreSQL/pgvector y MinIO; las herramientas disponibles cubren inventario de PDF, registro por SHA-256 y OCR local. Este ADR no implica que ya exista una aplicación clínica, gateway de IA, RAG o integración EHR. Symfony sigue siendo una posible evolución y no debe tratarse como stack activo sin un ADR nuevo.
