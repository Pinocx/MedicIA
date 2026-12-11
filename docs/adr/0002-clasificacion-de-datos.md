# ADR-0002: Clasificacion de datos (clinicos vs bibliografia)

- Estado: Aceptado
- Fecha: 2026-12-11

## Contexto
ADR-0001 y la Fase 0 asumian "solo datos sinteticos". Existe bibliografia
oftalmologica real ya recopilada, que no contiene datos de pacientes.

## Decision
- Historias clinicas: solo sinteticas (`CLINICAL_DATA_MODE=synthetic`, restriccion en BD).
- Bibliografia real: permitida en local, sin versionar, procesada localmente
  (`BIBLIOGRAPHY_PROCESSING=local`), con `rights_status` por documento.

## Consecuencias
- Embeddings locales (CPU) mientras el flag sea `local`.
- Pasar a proveedores externos para bibliografia requiere un nuevo ADR.
- La nueva ruta de ingesta de bibliografia real debe poder correr sin red.