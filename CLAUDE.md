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
   - El registro actual asigna `rights_status=personal_use` por defecto según `source_rules.json`; esto no verifica derechos. Confirmarlos manualmente antes de procesar o compartir cada fuente.
   - No pegar fragmentos largos de bibliografia en chats; usar los sinteticos de `data/synthetic/`.

## Otras restricciones
- **Costo cero.** Preferir software libre y servicios locales; avisar antes de proponer algo de pago.
- **MVP en Python/FastAPI.** Symfony solo despues y mediante ADR.
- **Cambios de arquitectura -> ADR** en `docs/adr/` (stack, modos de datos, modelo/dimension de embeddings, politica de proveedores de IA).
- Ninguna imagen o texto clinico sale a un proveedor externo sin pasar por la politica de datos del gateway.

## Pipeline (estado actual)
Implementado: inventario PDF -> registro de original por SHA-256 en MinIO/PostgreSQL -> OCR opcional local hacia MinIO `normalized/`.
Pendiente: extracción de texto normalizado, revisión PII automatizada, chunking, embeddings e indexación. No afirmar que los documentos están indexados ni que existe un detector PII hasta implementar esos pasos.

## Estilo de trabajo
- Responder en espanol.
- Entregar archivo por archivo, completos y listos para pegar, indicando la ruta.
- Cambios minimos y explicados; no reescribir archivos que no hacen falta.
- Secretos solo en `.env` (nunca en el codigo ni en `.env.example`).
- Cada endpoint o modulo nuevo trae su test basico.
- Si falta informacion, preguntar una sola cosa antes de asumir.
