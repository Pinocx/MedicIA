# Hoja de ruta

Todas las etapas llevan al objetivo de `docs/OBJETIVO.md`. Esta es la única numeración de etapas del proyecto.

**Estados:** Código listo = existe en el repositorio, sin que implique pruebas automáticas · Pendiente = no empezado.

## Etapa 01: Base de conocimiento

### A. Bibliografía

| Paso | Entrega | Estado |
|---|---|---|
| 1.1 | Inventario de PDF y registro de originales | Código listo, con tests |
| 1.2 | OCR local de PDF sin capa de texto | Código listo, con tests |
| 1.3 | Extracción de texto por página | Código listo, con tests; las secciones se detectan en 1.5 |
| 1.4 | Detección de datos personales | Código listo, con tests; las 17 páginas marcadas se excluyeron sin mirarlas y pueden revisarse en `/ui/revision` |
| 1.5 | División jerárquica en fragmentos | Código listo, con tests; sin marcadores ni encabezados conocidos no detecta secciones |
| 1.6 | Embeddings locales e indexación | Código listo, con tests; 79 documentos indexados (19.694 fragmentos) |
| 1.7 | Búsqueda híbrida con citas | Código listo, con tests; medida solo con los 33 reportes en inglés |

### B. Casos anteriores

| Paso | Entrega | Estado |
|---|---|---|
| 1.8 | Formato de caso y tablas de casos e imágenes | Código listo, con tests |
| 1.9 | Conjunto de casos sintéticos variados | Listo: 18 casos, con tests; falta revisión de un oftalmólogo |
| 1.10 | Cargador de casos con sus validaciones | Código listo, con tests; con imágenes, solo dibujos de la lista |
| 1.11 | Búsqueda de casos similares | Código listo, con tests; pesos y umbral provisionales (ADR-0006) |

**Se completa cuando:** ante un caso sintético, el sistema devuelve casos similares y fragmentos bibliográficos citados.

## Etapa 02: Asistencia al diagnóstico

| Paso | Entrega | Estado |
|---|---|---|
| 2.1 | Gateway multi-proveedor con política de datos | Código listo, con tests; solo Ollama local y modelo provisional (ADR-0007) |
| 2.2 | Carga y control de imágenes | Hecha para casos anteriores y desde la pantalla, solo dibujos sintéticos; control de calidad parcial, sin detectar fotos borrosas |
| 2.3 | Análisis descriptivo de imágenes | Pendiente; con un corte fijo, FLAIR no alcanza el mínimo en retinopatía diabética (ADR-0009) |
| 2.3.1 | Contrato, registro, orquestador y adaptador simulado | Código listo, con tests |
| 2.3.2 | Servicio local y adaptadores de FLAIR, RETFound y VisionFM | FLAIR funciona con sus pesos reales, solo en investigación; pasó un primer filtro en retinopatía diabética, optimista, y en glaucoma, por muy poco (ADR-0009); faltan imágenes de retinopatía que no haya visto y D-08. VisionFM funciona solo en investigación, por debajo de FLAIR; RETFound espera sus pesos |
| 2.3.3 | Modelo para OCT | Pendiente; espera D-09 |
| 2.4 | Diagnósticos diferenciales con casos y citas | Código listo, con tests, solo texto; ningún modelo evaluado razona con calidad suficiente |
| 2.5 | Interfaz del médico | Primera versión en `/ui`: caso, casos similares, bibliografía e imagen del fondo, solo para mirarla; diferenciales apagados por defecto (ADR-0010, propuesto) |
| 2.6 | Revisión: aceptar, editar o rechazar | Hecha; en la pantalla está apagada hasta tener un modelo apto. Cada revisión lleva un rol y un número declarados; no hay usuarios |

**Se completa cuando:** se cumple la sección 7 del PRD.

## Etapa 03: Evaluación

| Paso | Entrega | Estado |
|---|---|---|
| 3.1 | Evaluación con casos sintéticos no incluidos en la base | En curso: con `qwen3.8:27b`, los diagnósticos cumplen todo salvo los datos que señalan, 12,7 % con error y máximo 10 % ([resultados](../evaluation/evaluacion-sistema-3.md)). Las búsquedas de casos similares y de bibliografía por síntomas tampoco cumplieron en la evaluación 2 |
| 3.2 | Revisión de resultados por un oftalmólogo | Pendiente. El usuario prevé dársela en un servidor en línea (abajo) |
| 3.3 | ADR y revisión de privacidad para casos reales anonimizados | Pendiente |
| 3.4 | Validación clínica y evaluación regulatoria | Pendiente |

**Se completa cuando:** hay una decisión documentada sobre si puede usarse con casos reales y en qué condiciones.

## Revisión en línea por un oftalmólogo (lista en este equipo, sin publicar)
Está programada como una aplicación aparte ([ADR-0011](../adr/0011-revision-en-linea.md), propuesto;
[cómo usarla](../operations/revision-en-linea.md)). Falta que el usuario decida publicarla.

Decisión del usuario del 2026-12-30: al llegar a los pasos 2.4 y 3.2 se publicará una versión en línea para que un
oftalmólogo valide los signos de alarma, los casos y los criterios. Condiciones que se fijaron:
- Un ADR: hoy el sistema solo escucha en este equipo, sin usuarios ni contraseñas (ADR-0010).
- Acceso con contraseña, conexión cifrada y registro de quién respondió.
- **Dejar afuera la bibliografía.** Es de uso personal y no puede salir del equipo (ADR-0002); mostrarla en línea sería
  además compartir libros con derechos de autor. Los signos de alarma y los casos inventados no la necesitan.
- Solo casos inventados, con un aviso visible, y un alojamiento de costo cero o aprobado por el usuario.

## Siguiente paso

Los bloques A y B pueden avanzar en paralelo. El bloque B está programado; falta que un oftalmólogo revise los casos y el ADR-0006.
