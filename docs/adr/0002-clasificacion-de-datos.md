# ADR-0002: Clasificacion de datos (clinicos vs bibliografia)

- Estado: Aceptado. Modificado por ADR-0009: admite imágenes públicas solo para evaluar modelos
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

## Estado en el repositorio
La configuración valida `CLINICAL_DATA_MODE=synthetic` y `BIBLIOGRAPHY_PROCESSING=local` por defecto. El registro documental impide clasificar una fuente como `clinical_record`, y el OCR se ejecuta localmente. La etapa de embeddings todavía no existe. Las reglas de origen actuales incluyen `rights_status=personal_use` como valor por defecto; esto es una etiqueta técnica, no una verificación de licencia o autorización. Confirmar derechos para cada documento antes de procesarlo o compartirlo.
