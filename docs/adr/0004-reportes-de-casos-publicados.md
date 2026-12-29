# ADR-0004: Reportes de casos publicados como bibliografía

- Estado: Aceptado
- Fecha: 2026-12-29
- Complementa: ADR-0002

## Contexto
La base de conocimiento necesita diagnósticos reales. Las revistas médicas publican
reportes de casos anonimizados por sus autores, algunos con licencia que permite
reutilizarlos. ADR-0002 solo admite casos clínicos sintéticos.

## Decisión
1. Los reportes publicados se tratan como **bibliografía** (`doc_profile=case_report`),
   no como casos propios. Se citan como cualquier otra fuente.
2. Se obtienen de PubMed Central con `app.tools.fetch_case_reports`: solo licencia
   CC BY o CC0, no retractados y con suma de control correcta.
3. Se guardan en `data/incoming_originals/Diagnostics/`, fuera de Git, con un
   `manifest.csv` que conserva cita, DOI y licencia para la atribución.
4. No se convierten en registros de `clinical.cases`, que sigue siendo solo sintética.

## Consecuencias
- Pasan por la misma revisión de datos personales que el resto antes de indexarse.
- El procesamiento sigue siendo local (`BIBLIOGRAPHY_PROCESSING=local`).
- Los reportes suelen describir casos raros o atípicos: no representan la frecuencia
  real de las enfermedades.
- Extraer de ellos casos estructurados para la búsqueda de similares exige otro ADR.
