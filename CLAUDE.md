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
   La BD lo impone (`clinical_records_must_be_synthetic`).
2. **Bibliografía oftalmológica: puede ser real**, con estas condiciones:
   - Vive solo en `data/incoming_originals/` y MinIO local; nunca se commitea.
   - Procesamiento (extracción, embeddings) **local** (`BIBLIOGRAPHY_PROCESSING=local`).
     Enviar texto a APIs externas requiere cambiar el flag y dejarlo en un ADR.
   - El registro asigna `rights_status=personal_use` por defecto según `source_rules.json`;
     esto no verifica derechos. Confirmarlos antes de procesar o compartir cada fuente.
   - No pegar fragmentos largos de bibliografía en chats; usar los sintéticos de `data/synthetic/`.

## Otras restricciones
- **Costo cero.** Preferir software libre y servicios locales; avisar antes de proponer algo de pago.
- **MVP en Python/FastAPI.** Symfony solo después y mediante ADR.
- **Cambios de arquitectura -> ADR** en `docs/adr/` (stack, modos de datos, modelo/dimensión de embeddings, política de proveedores de IA).
- Ninguna imagen o texto clínico sale a un proveedor externo sin pasar por la política de datos del gateway.
- La similitud entre casos nunca se presenta como probabilidad de enfermedad.

## Estado actual
Implementado: inventario PDF -> registro del original por SHA-256 en MinIO/PostgreSQL -> OCR local opcional hacia MinIO `normalized/`.
Pendiente: extracción de texto, detección de datos personales, fragmentos, embeddings, indexación, casos anteriores, imágenes, gateway e interfaz. No afirmar que existen hasta implementarlos.

## Estilo de trabajo
- Responder en español.
- Entregar archivo por archivo, completos y listos para pegar, indicando la ruta.
- Cambios mínimos y explicados; no reescribir archivos que no hacen falta.
- Secretos solo en `.env` (nunca en el código ni en `.env.example`).
- Cada endpoint o módulo nuevo trae su test básico.
- Todo cambio de esquema incluye una migración para bases existentes.
- Si falta información, preguntar una sola cosa antes de asumir.
