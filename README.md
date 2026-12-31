# Medic IA

Medic IA asiste al oftalmólogo en el diagnóstico. A partir de los datos clínicos y las imágenes del paciente, propone diagnósticos diferenciales preliminares, apoyados en casos anteriores anonimizados con diagnóstico confirmado y en bibliografía citada. **El médico siempre revisa y decide.**

> **En desarrollo.** Hoy contiene la base de bibliografía y de casos sintéticos, sus búsquedas y el gateway de IA. No es una aplicación clínica ni está lista para usarse con pacientes.

## Estado actual

| Parte del objetivo | Estado |
|---|---|
| Bibliografía | Inventario, registro, OCR, texto por página y detección de datos de pacientes, fragmentos con sección y página, vectores locales y búsqueda con citas en 39 libros y documentos y 33 reportes de casos |
| Casos anteriores | Formato, tablas, 18 casos sintéticos y cargador y búsqueda de similares con pesos provisionales; faltan las imágenes |
| Imágenes | FLAIR funciona en un servicio local, solo para investigación, con una medición optimista en retinopatía diabética y otra débil en glaucoma ([ADR-0009](docs/adr/0009-imagenes-publicas-para-evaluar.md)); VisionFM funciona, por debajo de FLAIR en retinopatía diabética y sin medir en OCT, y RETFound espera sus pesos, ambos solo para investigación local. Los casos anteriores admiten solo dibujos sintéticos ([ADR-0008](docs/adr/0008-modelos-de-imagen.md)) |
| Gateway de IA | Política de datos y registro, solo con Ollama local |
| Diagnósticos diferenciales | Código listo, solo texto; el modelo probado no tiene calidad suficiente ([ADR-0007](docs/adr/0007-primer-proveedor-de-ia.md)) |
| Interfaz | Primera versión en `/ui`: caso, casos similares y bibliografía ([ADR-0010](docs/adr/0010-interfaz-web.md)). También la carga de una hoja en PDF y de un dibujo sintético del fondo de ojo, que solo se muestra. Los diferenciales y su revisión están apagados por defecto |

La infraestructura local ya incluye una API FastAPI, PostgreSQL con pgvector y MinIO. El plan completo está en `docs/implementation/roadmap.md`.

## Requisitos

Docker Desktop con Docker Compose. La imagen de la API incluye Python 3.12, Tesseract y OCRmyPDF.

Para los vectores hace falta además [Ollama](https://ollama.com) en el mismo equipo y el modelo del ADR-0005:

```powershell
ollama pull qwen3-embedding:0.6b
```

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

# 6. Extraer el texto de cada página hacia ingest.pages
docker compose exec api python -m app.ingest.extract --dry-run
docker compose exec api python -m app.ingest.extract

# 7. Buscar datos de pacientes en el texto
docker compose exec api python -m app.ingest.pii_scan --dry-run
docker compose exec api python -m app.ingest.pii_scan

# 8. Dividir en secciones y fragmentos los documentos limpios
docker compose exec api python -m app.ingest.chunk --dry-run
docker compose exec api python -m app.ingest.chunk

# 9. Crear los vectores con Ollama
docker compose exec api python -m app.ingest.embed --dry-run
docker compose exec api python -m app.ingest.embed
```

La extracción usa la versión con OCR si existe. Por defecto solo toma fuentes `open_access` o `licensed`; las `personal_use` se añaden con `--include-personal-use`, después de confirmar sus derechos. Los pasos 7, 8 y 9 usan los mismos criterios.

El paso 7 marca cada documento `clean` o `flagged` y guarda página y tipo en `ingest.pii_findings`, nunca el texto. Admite los datos de autores y editoriales; marca los que parecen de un paciente, incluida la fecha exacta de una consulta. La base impide indexar lo que no esté `clean`. Son reglas: `clean` no garantiza que no haya datos personales, no se analizan las imágenes de los PDF y todavía no hay forma de aprobar a mano un documento marcado.

Las páginas marcadas se revisan en `http://localhost:8000/ui/revision`: cada una se admite o se excluye. Una página excluida no llega a la búsqueda ni se puede abrir desde una cita. Con todas decididas, el documento pasa a `clean` y siguen los pasos 8 y 9.

El paso 8 crea fragmentos de hasta 1200 caracteres que nunca mezclan secciones. Las secciones salen de los marcadores del PDF o, si no sirven, de encabezados habituales de artículos; sin ninguno de los dos, los fragmentos quedan en la raíz del documento. Volver a extraer el texto borra los fragmentos, que se crean de nuevo con este paso.

El paso 9 tarda unos 170 segundos por cada 100 fragmentos en un equipo sin GPU. Guarda por lotes: si se interrumpe, al repetirlo continúa. Solo acepta un Ollama local y la versión del modelo evaluada en el ADR-0005. Si Ollama no usa el puerto habitual, indícalo con `OLLAMA_URL` en `.env`.

Los originales se guardan en `originals` y el OCR en `normalized/<sha256>/ocr.pdf`; el estado del OCR está en `ingest.documents.ocr_status`. Las reglas de clasificación están en `services/api/app/ingest/source_rules.json`; los derechos de cada fuente deben verificarse por separado.

### Buscar en la bibliografía
En <http://localhost:8000/docs>, o desde PowerShell:

```powershell
$cuerpo = [Text.Encoding]::UTF8.GetBytes('{"pregunta": "glaucoma causado por una catarata muy madura", "limite": 3}')
Invoke-RestMethod http://localhost:8000/bibliography/search -Method Post -ContentType "application/json" -Body $cuerpo | ConvertTo-Json -Depth 5
```

Cada resultado incluye documento, sección, páginas del PDF y el texto guardado; `GET /bibliography/chunks/{chunk_id}` abre la cita. Se omiten las referencias y los apartados administrativos. El orden no expresa probabilidad de enfermedad. Sin Ollama busca solo por palabras y lo avisa.

Para medir la búsqueda: `docker compose exec api python -m app.tools.evaluate_search`.

### Buscar casos similares
Después de cargar o modificar casos, crea sus vectores:

```powershell
docker compose exec api python -m app.cases.similar
```

`POST /cases/similar` recibe un caso **sintético** y devuelve los casos anteriores parecidos, con su diagnóstico confirmado, coincidencias y diferencias, o avisa si no hay ninguno. No reconoce urgencias, y sus pesos son provisionales ([ADR-0006](docs/adr/0006-similitud-entre-casos.md)).

Para medirla: `docker compose exec api python -m app.tools.evaluate_cases`.

## Gateway de IA
Todo uso de un modelo pasa por `app/gateway/`, que aplica la política de datos y lo registra en `ai.runs`. Usa Ollama en el mismo equipo. El modelo se elige con `AI_MODEL` en `.env`; el provisional es `qwen3.8:27b` ([ADR-0007](docs/adr/0007-primer-proveedor-de-ia.md)).

Para comprobarlo con un caso sintético y un modelo instalado:

```powershell
docker compose exec api python -m app.tools.try_gateway --modelo qwen2.5:7b
```

### ChatGPT o Claude (de pago, apagados)
Los conectores están programados, pero **no se probaron con los servicios reales** ([ADR-0012](docs/adr/0012-proveedores-externos.md)). El caso inventado sale de este equipo; los libros, no. Para encenderlos, creá una clave en la página de la empresa y completá `.env`:

| Variable | Valor por defecto | Uso |
|---|---|---|
| `AI_EXTERNAL_ENABLED` | `no` | `si` permite usar proveedores externos |
| `AI_MONTHLY_LIMIT_USD` | `0` | Tope de gasto por mes, en dólares. Con 0 no se envía nada |
| `AI_PROVIDER` | `ollama` | `openai` o `anthropic` |
| `AI_MODEL` | `qwen3.8:27b` | Uno de los modelos con precio del ADR-0012, por ejemplo `gpt-6.2-sol` o `claude-sonnet-5-6` |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | vacías | Solo hace falta la del proveedor elegido |

Después, `docker compose up -d api`. Para ver el gasto del mes: `docker compose exec api python -m app.tools.ai_spend`.

## Diagnósticos diferenciales
`POST /assistant/differentials` recibe un caso **sintético**, sin imágenes, y propone de 2 a 4 diagnósticos para que el médico los revise, cada uno con datos a favor y en contra, casos similares y citas; o se abstiene. Tarda varios minutos sin GPU.

`POST /assistant/differentials/{run_id}/reviews` guarda si el médico acepta, edita o rechaza cada diagnóstico, y su diagnóstico final, sin cambiar la propuesta. `run_id` viene en `trazabilidad`. `GET` en la misma ruta muestra el caso, la propuesta y todas sus revisiones. `GET /assistant/differentials` lista las propuestas guardadas, de la más reciente a la más antigua, y `GET /assistant/differentials/{run_id}` abre una con sus argumentos y citas.

`POST /cases/sheet` lee una hoja clínica **inventada**, en PDF con texto, y completa el formulario de `/ui` sin guardarla ([ADR-0010](docs/adr/0010-interfaz-web.md)). Para crear hojas de prueba a partir de los casos sintéticos: `docker compose exec api python -m app.tools.make_sheet` (quedan en `reports/hojas/`).

`POST /cases/image?ojo=OD` comprueba una imagen de fondo de ojo. Solo admite los dibujos de `data/synthetic/casos/imagenes/`; no la guarda ni la usa en los resultados. Si después se pide una propuesta a la IA, la imagen se guarda con el caso y se ve en «Casos guardados»; la IA no la recibe.

> **No es fiable todavía.** El mejor modelo probado, `qwen3.8:27b`, nombró los diagnósticos esperados en los casos inventados, pero se equivoca en uno de cada ocho datos que señala ([evaluación 3](docs/evaluation/evaluacion-sistema-3.md)). Necesita unos 18 GB de memoria libres. `qwen2.5:7b` y `qwen2.5:14b` solo sirven para probar el circuito.

Para probarlo con consultas de `data/eval/consultas-casos.json`:

```powershell
docker compose exec api python -m app.tools.try_assistant --modelo qwen3.8:27b si-02
```

## Interfaz
Con los servicios en marcha y Ollama abierto, entrá en <http://localhost:8000/ui>. Permite cargar un caso inventado y ver casos similares y bibliografía con sus citas. No guarda el caso ni ofrece diagnósticos diferenciales, salvo que se enciendan para pruebas con `DIFFERENTIALS_DRAFT=true` en `.env` ([ADR-0010](docs/adr/0010-interfaz-web.md)).

## Revisión por un oftalmólogo
Una aplicación aparte, con clave y sin bibliografía, para corregir las alarmas, los casos y las respuestas de la IA. Funciona solo en este equipo; no está publicada ([cómo usarla](docs/operations/revision-en-linea.md), [ADR-0011](docs/adr/0011-revision-en-linea.md)).

## Signos de alarma
`POST /assistant/alarms` señala posibles urgencias, sin IA, con una lista de preguntas de sí o no y reglas sobre el texto. Está **apagado**: es un [borrador](docs/specialties/signos-de-alarma.md) que debe aprobar un oftalmólogo. Para probarlo con casos sintéticos, `ALARMS_DRAFT=true` en `.env`.

## Modelos de imagen
`app/vision/` elige un modelo del registro (`app/vision/registry.json`), aplica la política de datos y guarda cada uso en `ai.vision_runs`. Los modelos corren en `services/vision/`, un servicio aparte y sin salida a internet. FLAIR funciona, **solo para investigación**; pasó un primer filtro en retinopatía diabética y, por muy poco, en glaucoma; eso no lo valida. No hay endpoint. Se configura en `.env`:

| Variable | Valor por defecto | Uso |
|---|---|---|
| `VISION_MODELS` | vacío | Modelos habilitados, separados por comas y por orden de preferencia |
| `VISION_MODE` | `comercial` | `comercial` excluye los modelos simulados y los que no tengan derechos comerciales verificados; `investigacion` permite además comparar varios |
| `VISION_URL` | `http://vision:8100` | Servicio local de modelos |
| `RETFOUND_USO_COMERCIAL` | `no` | `si` habilita RETFound en modo comercial. **Solo con la autorización escrita de los autores** |
| `VISIONFM_USO_COMERCIAL` | `no` | Lo mismo para VisionFM |

Para iniciar el servicio:

```bash
docker compose --profile vision up -d --build vision
```

Los pesos van en `data/models/`, que Git ignora. Cada archivo debe coincidir con el SHA-256 del registro:

| Modelo | Archivo | Licencia y acceso |
|---|---|---|
| `flair` | `flair/model.safetensors` y `flair/vocab.txt` (de Bio_ClinicalBERT) | Apache 2.0 y MIT; 533 MB, sin cuenta |
| `retfound-cfp`, `retfound-oct` | `retfound/RETFound_mae_natureCFP.pth`, `retfound/RETFound_mae_natureOCT.pth` | CC BY-NC 4.0; 4 GB cada uno, con cuenta y formulario |
| `visionfm-fundus`, `visionfm-oct` | `visionfm/VFM_Fundus_weights.pth`, `visionfm/VFM_OCT_weights.pth` | No comercial; 1,5 GB cada uno, en Google Drive, sin cuenta |

Las direcciones y versiones exactas están en el registro. Para probar un modelo con dibujos sintéticos (`--modelo visionfm-oct`, por ejemplo; por defecto, FLAIR):

```bash
docker compose exec api python -m app.tools.try_vision
```

Para medir FLAIR, copiá `B. Disease Grading.zip` de IDRiD y el ZIP de HYGD, con el nombre `hygd-1.1.0.zip`, en `data/eval_images/`, sin descomprimirlos ([ADR-0009](docs/adr/0009-imagenes-publicas-para-evaluar.md)):

```bash
docker compose exec api python -m app.tools.evaluate_vision                   # IDRiD, retinopatía diabética
docker compose exec api python -m app.tools.evaluate_vision --conjunto hygd   # HYGD, glaucoma
docker compose exec api python -m app.tools.evaluate_vectors                  # HYGD, vectores de VisionFM y FLAIR, con controles
docker compose exec api python -m app.tools.evaluate_vectors --conjunto idrid  # lo mismo en IDRiD, retinopatía diabética
```

Al pasar un permiso a `si`, hay que tener los pesos copiados y reiniciar con `docker compose up -d api`. El permiso resuelve la licencia, no la calidad: el nivel de validación no cambia.

Copiar los pesos no habilita un modelo: debe figurar como `disponible` en el registro y en `VISION_MODELS`.
Pruebas del servicio, con pesos al azar: `docker compose --profile test run --rm --build vision-test`.

## Reportes de casos publicados

Descarga de PubMed Central reportes de casos oftalmológicos con licencia CC BY o CC0:

```powershell
docker compose exec api python -m app.tools.fetch_case_reports --dry-run
docker compose exec api python -m app.tools.fetch_case_reports --per-condition 5
```

Los PDF quedan en `data/incoming_originals/Diagnostics/`, con su cita y licencia en `manifest.csv`. Después se ejecuta la ingesta anterior desde el paso 1. Se tratan como bibliografía (ADR-0004).

## Casos anteriores

Carga en `clinical.cases` los casos sintéticos de `data/synthetic/casos/`:

```powershell
docker compose exec api python -m app.cases.load --dry-run
docker compose exec api python -m app.cases.load            # con --update reemplaza los casos que cambiaron
```

Rechaza los casos sin diagnóstico confirmado, no sintéticos, duplicados, con posibles datos personales o con imágenes, cuya carga aún no existe. Se puede repetir; para reemplazar un caso que cambió, añade `--update`. El detector de datos personales usa reglas y no reconoce un nombre suelto: no sirve para dar por anonimizado un caso real.

## Migraciones

El servicio `migrate` aplica los cambios de esquema pendientes en cada `docker compose up`, también en bases existentes y sin borrar datos. Las migraciones están en `services/api/app/migrations/`. Una migración ya aplicada no se edita: se crea otra.

## Tests

```powershell
docker compose --profile test run --rm --build test
```

Cubren la salud de la API, las migraciones, el formato, el conjunto y la carga de los casos, el detector de datos personales, el registro, el OCR, la extracción y división del texto, la comparación y creación de embeddings y el descargador. Las pruebas de base de datos usan una base temporal que se borra al terminar.

## Copia de seguridad
```powershell
docker compose --profile backup run --rm backup
```
Copia la base y los archivos a `backups/`, fuera de Git. Cómo comprobarla y restaurarla: [copia-de-seguridad.md](docs/operations/copia-de-seguridad.md).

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
