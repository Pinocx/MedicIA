# Backlog

**Versión:** 0.3. Reemplaza `docs/futuro/backlog-v0.2.md`. Los identificadores `MIA-` son nuevos; los `MED-` pertenecen al backlog archivado.

Cada historia corresponde a un paso de la hoja de ruta y a requisitos del PRD. No se añade ninguna que no sirva al objetivo.

## Etapa 01-A: Bibliografía

| ID | Historia | Paso | Requisitos | Se acepta cuando |
|---|---|---|---|---|
| MIA-01 | **Hecha.** Tests de registro y OCR | 1.1, 1.2 | RF-14 | Cubren duplicados, clasificación y errores |
| MIA-02 | **Hecha.** Estado del OCR en la base | 1.2 | RF-14 | La base refleja qué documentos tienen OCR |
| MIA-03 | **Hecha.** Extracción de texto | 1.3 | RF-15 | Cada texto conserva documento y página |
| MIA-04 | **Hecha.** Detección de datos personales | 1.4 | RF-03, RF-09 | Detecta el ejemplo de `pii_negative_tests/`; lo dudoso no se indexa |
| MIA-05 | **Hecha.** División jerárquica | 1.5 | RF-15 | Cada fragmento conoce su sección y página |
| MIA-06 | **Hecha.** Embeddings locales | 1.6 | RF-14 | ADR aprobado; funciona sin red |
| MIA-07 | **Hecha.** Búsqueda híbrida con citas | 1.7 | RF-14, RF-15 | Toda cita lleva a un fragmento real |

## Etapa 01-B: Casos anteriores

| ID | Historia | Paso | Requisitos | Se acepta cuando |
|---|---|---|---|---|
| MIA-08 | **Hecha.** Formato y tablas de casos e imágenes | 1.8 | RF-01, RF-05, RF-08 | El ejemplo existente es válido; la base impide casos no sintéticos |
| MIA-09 | **Hecha.** Casos sintéticos variados | 1.9 | RF-08 | Cubren las tres condiciones iniciales, casos normales y casos dudosos |
| MIA-10 | **Hecha**, con imágenes desde MIA-14. Cargador de casos | 1.10 | RF-08, RF-09 | Rechaza casos sin diagnóstico confirmado, no sintéticos o con datos personales |
| MIA-11 | **Hecha, con pesos provisionales** (ADR-0006 sin aceptar). Búsqueda de casos similares | 1.11 | RF-10 a RF-13 | Devuelve coincidencias y diferencias; avisa si no hay casos similares |

## Etapa 02: Asistencia al diagnóstico

| ID | Historia | Paso | Requisitos | Se acepta cuando |
|---|---|---|---|---|
| MIA-12 | **Hecha, con modelo provisional** (ADR-0007 sin aceptar). ChatGPT y Claude, programados y apagados, sin probar con los servicios reales (ADR-0012). Contrato del gateway y un primer proveedor | 2.1 | RF-21, RF-23 | Cambiar de proveedor no afecta al resto |
| MIA-13 | **Hecha.** Política de datos del gateway | 2.1 | RF-22 | Lo no permitido se bloquea y se registra |
| MIA-14 | **Hecha para casos anteriores**, solo dibujos de la lista `SHA256SUMS`. El control de calidad frena fotos oscuras, sin color o chicas, no las borrosas (ADR-0009). Desde la pantalla se carga, se muestra y se guarda con el caso consultado, sin usarla en los resultados. Carga y control de imágenes | 2.2 | RF-02 a RF-05, RF-07 | Conserva original, modalidad y ojo; rechaza lo no admitido |
| MIA-15 | **Medido y no apto:** FLAIR deja pasar 11 de 64 enfermos con retinopatía diabética (ADR-0009); no se muestra. Falta un clasificador entrenado con imágenes autorizadas. Hallazgos descriptivos de imágenes | 2.3 | RF-06, RF-07 | Se abstiene con imágenes no aptas |
| MIA-23 | **Hecha, sin modelos reales** (ADR-0008 sin aceptar). Contrato, registro, orquestador y adaptador simulado de modelos de imagen | 2.3.1 | RF-06, RF-22, RF-23, RF-27 | Se elige por configuración; sin derechos comerciales verificados no arranca en modo comercial; un fallo no detiene a los demás |
| MIA-24 | **Hecha, solo para investigación** (el uso comercial espera D-08; pasó un primer filtro en retinopatía diabética y, por muy poco, en glaucoma, ADR-0009). FLAIR | 2.3.2 | RF-04, RF-06, RF-27 | Funciona sin red; comprueba el SHA-256; la similitud no se muestra como probabilidad |
| MIA-25 | Modelo para OCT | 2.3.3 | RF-04, RF-06 | D-09 resuelta; evaluado con separación por paciente |
| MIA-26 | **VisionFM funciona, por debajo de FLAIR en retinopatía y sin medir en OCT; RETFound espera sus pesos.** Solo investigación; el modo comercial exige un permiso en `.env`. RETFound y VisionFM | 2.3.2 | RF-04, RF-06, RF-27 | Funcionan sin red; comprueban el SHA-256; no arrancan en modo comercial sin ese permiso |
| MIA-27 | **Código listo, apagado** hasta que un especialista apruebe el protocolo; detecta 15 de 22 urgencias inventadas, no basta solo. Signos de alarma por reglas fijas y lista de sí o no | 2.4 | Falta en el PRD | No depende de ningún modelo; señala el dato; una lista vacía no descarta una urgencia |
| MIA-16 | **Código listo, solo texto; calidad insuficiente.** `qwen3.8:27b` es el mejor: nombra lo esperado y las urgencias, pero falla en el 12,7 % de los datos que señala (máximo, 10 %). Una segunda pasada de revisión se probó y se descartó (D-04). Diagnósticos diferenciales | 2.4 | RF-16 a RF-20 | Cada hipótesis incluye evidencia a favor y en contra |
| MIA-17 | **Primera versión** (`/ui`, ADR-0010 propuesto): caso, casos similares, bibliografía e imagen del fondo, solo para mirarla; los diferenciales, apagados por defecto. Interfaz del médico | 2.5 | RF-01, RF-02, RF-20 | Se completa un caso de principio a fin |
| MIA-18 | **Hecha, apagada por defecto en la pantalla** (`DIFFERENTIALS_DRAFT`). El caso se guarda con su propuesta y se consulta en un historial. Cada revisión lleva un rol y un número declarados; no hay usuarios. Revisión médica | 2.6 | RF-24 a RF-26 | Se conservan la propuesta y la decisión |

## Etapa 03: Evaluación

| ID | Historia | Paso | Se acepta cuando |
|---|---|---|---|
| MIA-19 | **Tres evaluaciones hechas**, 28 casos inventados; falta la de un oftalmólogo. Evaluación de búsqueda y diagnóstico | 3.1 | Métricas y casos versionados; ningún caso evaluado está en la base |
| MIA-20 | **Hoja lista** (`app/tools/review_sheet.py`); falta el especialista. Revisión por un oftalmólogo | 3.2 | Observaciones documentadas |
| MIA-21 | Decisión sobre casos reales anonimizados | 3.3 | ADR y revisión de privacidad aprobados o rechazados |
| MIA-22 | Plan de validación clínica y regulatoria | 3.4 | Revisado por especialistas competentes |

## Reglas
- Ninguna historia se cierra sin tests y criterios cumplidos.
- Los cambios de alcance o de arquitectura requieren un ADR.
