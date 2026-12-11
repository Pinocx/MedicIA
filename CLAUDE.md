# Reglas del proyecto Medic IA

## Contexto
Sistema de apoyo al diagnostico oftalmologico (RAG: bibliografia + historias
clinicas anonimas). Es una **ayuda para el medico, no un diagnostico**: toda
salida es preliminar y exige revision humana.

## Datos: dos categorias con reglas distintas
1. **Historias clinicas / datos de pacientes: SOLO sinteticos.** Nunca generar, pedir
   ni pegar datos reales. Cambiarlo requiere ADR y revision de privacidad.
   La BD lo impone (`clinical_records_must_be_synthetic`).
2. **Bibliografia oftalmologica: puede ser real**, con estas condiciones:
   - Vive solo en `data/incoming_originals/` y MinIO local; nunca se commitea.
   - Procesamiento (extraccion, embeddings) **local** (`BIBLIOGRAPHY_PROCESSING=local`).
     Enviar texto a APIs externas requiere cambiar el flag y dejarlo en un ADR.
   - Cada documento lleva `rights_status` (por defecto `unreviewed`).
   - No pegar fragmentos largos de bibliografia en chats; usar los sinteticos de `data/synthetic/`.

## Otras restricciones
- **Costo cero.** Preferir software libre y servicios locales; avisar antes de proponer algo de pago.
- **MVP en Python/FastAPI.** Symfony solo despues y mediante ADR.
- **Cambios de arquitectura -> ADR** en `docs/adr/` (stack, modos de datos, modelo/dimension de embeddings, politica de proveedores de IA).
- Ninguna imagen o texto clinico sale a un proveedor externo sin pasar por la politica de datos del gateway.

## Pipeline (Etapa 01)
original -> normalizado -> indexado. Chunking jerarquico (documento > seccion > subseccion > chunk).
Verificacion de PII antes de indexar; ante duda, `pii_status = 'flagged'` y no se indexa.

## Estilo de trabajo
- Responder en espanol.
- Entregar archivo por archivo, completos y listos para pegar, indicando la ruta.
- Cambios minimos y explicados; no reescribir archivos que no hacen falta.
- Secretos solo en `.env` (nunca en el codigo ni en `.env.example`).
- Cada endpoint o modulo nuevo trae su test basico.
- Si falta informacion, preguntar una sola cosa antes de asumir.