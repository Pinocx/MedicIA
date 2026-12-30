# Modelo de datos

> Existen `ingest.documents`, `ingest.pages`, `ingest.pii_findings`, `clinical.cases` y `clinical.case_images`, definidas en `services/api/app/migrations/`. También `ingest.sections`, `ingest.chunks` e `ingest.chunk_embeddings`. Lo demás es una propuesta que se concretará en la Etapa 02.

## Entidades

| Entidad | Contenido principal | Estado |
|---|---|---|
| `documents` | Origen, SHA-256, etapa, derechos, estado del OCR y estado de datos personales | Existe |
| `pages` | Texto de cada página, documento, número de página y origen (original u OCR) | Existe |
| `pii_findings` | Página y tipo de cada posible dato de paciente, sin el texto | Existe |
| `pii_reviews` | Decisión de una persona sobre cada página marcada: admitirla o excluirla. Vale mientras no cambie el texto de la página | Existe |
| `sections` | Jerarquía de secciones, página y origen del título | Existe |
| `chunks` | Texto, palabras para buscar, documento, sección y páginas | Existe |
| `chunk_embeddings` | Vector de cada fragmento, modelo y su identificador | Existe |
| `cases` | Datos clínicos, texto, diagnóstico confirmado e indicador sintético | Existe, con cargador |
| `case_embeddings` | Vector del texto clínico, sin el diagnóstico | Existe |
| `case_images` | Caso, modalidad, ojo, SHA-256 y referencia en MinIO | Existe; la llena `app.cases.load` con dibujos sintéticos de la lista admitida |
| `clinical.consultations` | Caso en estudio que originó una propuesta de la IA, y sus datos numerados como los vio el modelo. No se modifica | Existe, solo para casos sintéticos |
| `clinical.consultation_images` | Imagen de cada ojo que acompañaba al caso en estudio: ojo, SHA-256 y referencia en MinIO. La IA no la recibe. No se modifica | Existe, solo para dibujos sintéticos |
| `ai.runs` | Tarea, proveedor, modelo, versión, tipos de dato, estado, motivo de bloqueo y salida | Existe |
| `ai.run_sources` | Lo enviado en cada uso, con la etiqueta que vio el modelo. Los fragmentos, solo hasta la versión 3 de las instrucciones; después están en `clinical.consultations.citations` | Existe |
| `ai.vision_runs` | Imagen, modalidad, ojo, tarea, modelo, checkpoint, estado, tipo de salida, vector y nivel de validación | Existe, solo para imágenes sintéticas |
| `ai.reviews` | Decisión por hipótesis, correcciones, diagnóstico final, comentario, y rol y número de quien revisa. No se modifica: una corrección es otra fila | Existe |

## Reglas
- `cases` contiene casos anteriores confirmados; `consultations`, casos en estudio. No se mezclan.
- Un caso sin diagnóstico confirmado no entra en `cases`.
- La base impide casos no sintéticos en `documents`, `cases` y `consultations`.
- Los datos por ojo se guardan como OD y OI, nunca como un único valor.
- La propuesta de la IA no se sobrescribe con la decisión del médico: la base impide modificar un uso terminado (`ai.runs`) o una revisión.
- Los archivos no se guardan en PostgreSQL.

## Cambios de esquema
`db/init/` solo activa pgvector en una base nueva. Todas las tablas se crean con migraciones numeradas, que el servicio `migrate` aplica una sola vez.
