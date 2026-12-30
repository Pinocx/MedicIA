# Medic IA: requisitos del producto

**Versión:** 0.4
**Fecha:** 2026-12-29
**Reemplaza:** `docs/futuro/PRD-v0.2.md`

> Describe lo que se va a construir, no lo que ya existe. El estado real está en `docs/implementation/roadmap.md`.

## 1. Objetivo

Definido en `docs/OBJETIVO.md`. Resumen: asistir al oftalmólogo con diagnósticos diferenciales preliminares, a partir de datos clínicos e imágenes, apoyados en casos anteriores confirmados y bibliografía citada.

## 2. Usuario

Un médico oftalmólogo que consulta un caso. En el MVP hay un solo usuario, en un equipo local.

## 3. Requisitos funcionales

### 3.1 Caso actual
- **RF-01** Introducir motivo de consulta, antecedentes, síntomas, agudeza visual, presión intraocular y hallazgos del examen, indicando el ojo (OD/OI) cuando corresponda.
- **RF-02** Adjuntar una o varias imágenes indicando modalidad y ojo.
- **RF-03** Comprobar formato, tamaño y datos personales antes de usar el caso.

### 3.2 Imágenes
- **RF-04** Admitir primero fotografía de fondo de ojo; después, imágenes de OCT.
- **RF-05** Conservar siempre el original y su SHA-256. Todo derivado apunta a su original.
- **RF-06** Analizar las imágenes con un modelo multimodal o especializado, siempre bajo la política de datos del gateway, y obtener hallazgos descriptivos, separados de las hipótesis diagnósticas.
- **RF-07** Abstenerse si la imagen es de mala calidad o de una modalidad no admitida.
- **RF-27** Distinguir características, similitud y clasificación, e indicar el nivel de validación de cada resultado (ADR-0008).

### 3.3 Casos anteriores
- **RF-08** Cargar casos anonimizados con diagnóstico confirmado y, si las hay, sus imágenes.
- **RF-09** Rechazar casos sin diagnóstico confirmado o con posibles datos personales.
- **RF-10** Recuperar los casos más similares al actual, combinando datos clínicos y texto.
- **RF-11** Mostrar de cada caso su identificador, diagnóstico confirmado, coincidencias y diferencias.
- **RF-12** No presentar la similitud como probabilidad de enfermedad.
- **RF-13** Indicar claramente cuando no hay casos suficientemente similares.

### 3.4 Bibliografía
- **RF-14** Buscar por texto y por significado en las fuentes indexadas.
- **RF-15** Citar documento, sección y página. Toda cita debe corresponder a un fragmento real.

### 3.5 Diagnóstico asistido
- **RF-16** Proponer varios diagnósticos diferenciales ordenados, nunca uno como definitivo.
- **RF-17** Incluir en cada hipótesis hallazgos a favor, hallazgos en contra, casos similares y citas.
- **RF-18** Indicar los datos que faltan y la incertidumbre.
- **RF-19** Abstenerse cuando la información sea insuficiente.
- **RF-20** Distinguir a la vista datos del médico, hallazgos de la IA, casos anteriores y bibliografía.

### 3.6 Gateway de IA
- **RF-21** Permitir cualquier proveedor externo o modelo local sin cambiar el resto del sistema.
- **RF-22** Aplicar la política de datos antes de cada envío y bloquear lo que no esté permitido.
- **RF-23** Registrar proveedor, modelo, versión, fecha y fuentes usadas.

### 3.7 Revisión médica
- **RF-24** El médico acepta, edita o rechaza cada resultado.
- **RF-25** Guardar la decisión y el diagnóstico final junto a la propuesta original.
- **RF-26** Un caso revisado no pasa a la base de casos anteriores automáticamente: requiere diagnóstico confirmado, anonimización y aprobación expresa.

## 4. Condiciones para evaluar primero

Glaucoma, retinopatía diabética y degeneración macular asociada a la edad. Después, según la calidad de los datos: catarata, conjuntivitis, errores refractivos y desprendimiento de retina.

## 5. Requisitos no funcionales

- **Datos clínicos:** solo sintéticos (ADR-0002), salvo imágenes públicas para evaluar modelos (ADR-0009).
- **Bibliografía:** procesamiento local y revisión de derechos por documento.
- **Uso previsto:** comercial en el futuro. Modelos, datos y dependencias del producto necesitan derechos que lo permitan (ADR-0008).
- **Costo:** cero; software libre y servicios locales de preferencia.
- **Stack:** Python 3.12/FastAPI, PostgreSQL con pgvector, MinIO y Docker Compose.
- **Idioma:** interfaz y respuestas en español; fuentes en español e inglés.
- **Seguridad clínica:** ver `docs/architecture/clinical-safety.md`.

## 6. Fuera de alcance

Diagnóstico autónomo, prescripción, otras especialidades, multi-tenant, SaaS, integración EHR/FHIR/DICOM, facturación y entrenamiento de modelos desde cero.

## 7. El MVP está completo cuando

Un médico puede cargar un caso sintético con una imagen y recibir diagnósticos diferenciales con casos similares y citas verificables, y después aceptar, editar o rechazar el resultado. Los criterios están en `docs/acceptance-tests.md`.

Completar el MVP no equivale a una validación clínica ni autoriza su uso con pacientes.
