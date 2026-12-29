# Modelo de datos

> Solo existe `ingest.documents` (`db/init/02-ingest-schema.sql`). Lo demás es una propuesta que se concretará en MIA-05, MIA-08 y las historias de la Etapa 02.

## Entidades

| Entidad | Contenido principal | Estado |
|---|---|---|
| `documents` | Origen, SHA-256, etapa, derechos y estado de datos personales | Existe |
| `chunks` | Texto, documento, sección, página y vector | Propuesta |
| `cases` | Datos clínicos, texto, diagnóstico confirmado e indicador sintético | Propuesta |
| `case_images` | Caso, modalidad, ojo, SHA-256 y referencia en MinIO | Propuesta |
| `consultations` | Caso actual introducido por el médico | Propuesta |
| `consultation_images` | Imágenes del caso actual | Propuesta |
| `ai_runs` | Proveedor, modelo, versión, política aplicada y salida | Propuesta |
| `ai_run_sources` | Casos y fragmentos usados en cada respuesta | Propuesta |
| `reviews` | Decisión, cambios y diagnóstico final | Propuesta |

## Reglas
- `cases` contiene casos anteriores confirmados; `consultations`, casos en estudio. No se mezclan.
- Un caso sin diagnóstico confirmado no entra en `cases`.
- La base debe impedir casos no sintéticos en `cases` y `consultations`, como ya hace en `documents`.
- Los datos por ojo se guardan como OD y OI, nunca como un único valor.
- La propuesta de la IA no se sobrescribe con la decisión del médico.
- Los archivos no se guardan en PostgreSQL.

## Cambios de esquema
`db/init/` solo se ejecuta con una base vacía. Todo cambio debe incluir también una migración para las bases existentes.
