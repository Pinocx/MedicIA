# Reglas del proyecto Medic IA

## Objetivo único
Medic IA asiste al oftalmólogo en el diagnóstico. A partir de los datos clínicos y
las imágenes del paciente, propone diagnósticos diferenciales preliminares, apoyados
en casos anteriores anonimizados con diagnóstico confirmado y en bibliografía citada.
El médico siempre revisa y decide.

Detalle en `docs/OBJETIVO.md`. Si una tarea no sirve a este objetivo, avisar antes de hacerla.
`docs/futuro/` no es vigente: no tomar requisitos de ahí.

## Orden de prioridad de los documentos
1. `docs/OBJETIVO.md`
2. `docs/adr/` (prevalece el ADR aceptado más reciente)
3. `docs/PRD.md`
4. `docs/architecture/` y `docs/specialties/ophthalmology.md`
5. `docs/implementation/roadmap.md` y `docs/backlog.md`

Ante una contradicción, avisar; no elegir en silencio.

## Datos: dos categorías con reglas distintas
1. **Historias clínicas, casos e imágenes de pacientes: SOLO sintéticos.** Nunca generar,
   pedir ni pegar datos reales. Cambiarlo requiere ADR y revisión de privacidad.
   Única excepción (ADR-0009): conjuntos públicos aprobados, solo para evaluar modelos, en
   `data/eval_images/`; nunca como casos ni en el repositorio.
   La BD lo impone (`clinical_records_must_be_synthetic`).
2. **Bibliografía oftalmológica: puede ser real**, con estas condiciones:
   - Vive solo en `data/incoming_originals/` y MinIO local; nunca se commitea.
   - Procesamiento (extracción, embeddings) **local** (`BIBLIOGRAPHY_PROCESSING=local`).
     Enviar texto a APIs externas requiere cambiar el flag y dejarlo en un ADR.
   - El registro asigna `rights_status=personal_use` por defecto según `source_rules.json`;
     esto no verifica derechos. Confirmarlos antes de procesar o compartir cada fuente.
   - Los reportes de casos publicados son bibliografía, no casos propios (ADR-0004).
   - No pegar fragmentos largos de bibliografía en chats; usar los sintéticos de `data/synthetic/`.

## Otras restricciones
- **Costo cero.** Preferir software libre y servicios locales; avisar antes de proponer algo de pago.
- **Uso futuro comercial.** Modelos, datos y dependencias del producto deben permitirlo; avisar si alguno no lo hace (ADR-0008, propuesto).
- **MVP en Python/FastAPI.** Symfony solo después y mediante ADR.
- **Cambios de arquitectura -> ADR** en `docs/adr/` (stack, modos de datos, modelo/dimensión de embeddings, política de proveedores de IA).
- Ninguna imagen o texto clínico sale a un proveedor externo sin pasar por la política de datos del gateway.
- La similitud entre casos nunca se presenta como probabilidad de enfermedad.

## Estado actual
Implementado: inventario PDF -> registro del original por SHA-256 en MinIO/PostgreSQL -> OCR local opcional hacia MinIO `normalized/` -> texto por página en `ingest.pages` (`app.ingest.extract`, por defecto solo fuentes `open_access` o `licensed`) -> detección de datos de pacientes (`app.ingest.pii_scan`); la base impide indexar lo que no esté `clean`, y una persona decide sobre cada página marcada en `/ui/revision` (`app/ingest/review.py`) -> secciones y fragmentos (`app.ingest.chunk`) -> vectores locales con Ollama (`app.ingest.embed`, ADR-0005) -> búsqueda por significado y palabras con citas (`app/search/`, `POST /bibliography/search`).
También: descarga de reportes de casos con licencia abierta, migraciones, formato y tablas de casos (`clinical.cases`), 18 casos sintéticos, su cargador (`app.cases.load`, con imágenes solo de la lista de dibujos sintéticos) y la búsqueda de casos similares (`app.cases.similar`, `POST /cases/similar`, con pesos provisionales del ADR-0006); el gateway de IA con política de datos y registro (`app/gateway/`, Ollama local, ADR-0007 propuesto; conectores para ChatGPT y Claude con tope de gasto mensual, apagados y sin probar con los servicios reales, ADR-0012 propuesto), que usa un detector de datos personales por reglas (`app/privacy/pii.py`); la base común para modelos de imagen (`app/vision/`, ADR-0008 propuesto), con un servicio local sin red (`services/vision/`) y adaptadores para FLAIR, RETFound y VisionFM, FLAIR en funcionamiento, en modo investigación, VisionFM también, por debajo de FLAIR en retinopatía diabética, no concluyente en glaucoma y sin medir en OCT (ADR-0009), y RETFound a la espera de sus pesos, ambos sin uso comercial salvo permiso declarado en `.env`; FLAIR tiene un primer filtro superado en retinopatía diabética y, por muy poco, en glaucoma (ADR-0009); los diagnósticos diferenciales solo con texto (`app/assistant/`, `POST /assistant/differentials`), sin un modelo de calidad suficiente; la revisión del médico, por API y en la pantalla, apagada por defecto con `DIFFERENTIALS_DRAFT` (`app/assistant/reviews.py`, `/assistant/differentials/{run_id}/reviews`), con el caso sintético guardado junto a la propuesta (`clinical.consultations`) y un historial desde el que también se revisa; los signos de alarma por reglas y lista de sí o no (`app/assistant/alarms.py`), en borrador y apagados; la primera versión de la interfaz (`app/web/`, `/ui`, ADR-0010 propuesto), con casos similares, bibliografía, la página original de cada cita y la carga de una hoja clínica inventada en PDF con texto (`app/cases/sheet.py`, `POST /cases/sheet`) y de un dibujo sintético de fondo de ojo por ojo, que no interviene en los resultados (`POST /cases/image`) y se guarda con el caso si se pide una propuesta a la IA, que no la recibe (`clinical.consultation_images`).
Además, una aplicación aparte para que un oftalmólogo revise alarmas, casos y respuestas de la IA (`app/revision/`, ADR-0011 propuesto), con clave y sin acceso a la base ni a la bibliografía; solo en este equipo, sin publicar. Admite hojas clínicas inventadas en PDF, que otro contenedor (`app/tools/responder_hojas.py`) pasa a la IA para que el médico corrija la propuesta.
Pendiente: que la imagen cargada intervenga en los resultados, detección de fotos borrosas (el control de calidad, `app/vision/quality.py`, solo frena las oscuras, sin color o chicas), evaluación de FLAIR en retinopatía diabética con imágenes que no haya visto, modelo para OCT, un modelo fiable para los diferenciales, usuarios que prueben la identidad de quien revisa (hoy se declara un rol y un número). No afirmar que existen hasta implementarlos.

## Estilo de trabajo
- Responder en español.
- Entregar archivo por archivo, completos y listos para pegar, indicando la ruta.
- Cambios mínimos y explicados; no reescribir archivos que no hacen falta.
- Secretos solo en `.env` (nunca en el código ni en `.env.example`).
- Cada endpoint o módulo nuevo trae su test básico.
- Todo cambio de esquema va en una migración nueva en `services/api/app/migrations/`; no editar las ya aplicadas.
- Si falta información, preguntar una sola cosa antes de asumir.

## Política de tiempo límite para decisiones del usuario
-  Siempre que el agente presente una decisión que requiera la intervención del usuario, deberá iniciar un periodo de espera de 2 minutos.
-  Si el usuario no responde en un plazo de 2 minutos, el agente deberá seleccionar y ejecutar automáticamente la opción más recomendada.
-  El agente deberá priorizar la opción que ofrezca el mejor equilibrio entre eficacia, fiabilidad, seguridad y alineación con los objetivos del proyecto.
-  El agente no deberá interrumpir el flujo de trabajo ni solicitar nuevamente una confirmación para la misma decisión.
-  El agente deberá documentar la decisión, su justificación y el hecho de que fue tomada automáticamente debido al vencimiento del tiempo límite.
-  El agente deberá continuar trabajando sin interrupciones innecesarias.
