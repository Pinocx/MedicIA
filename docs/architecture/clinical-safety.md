# Seguridad clínica

> No hay ninguna función clínica activa. Medic IA no debe usarse con pacientes.

## Principios
- La IA propone; el médico decide.
- Todo resultado es preliminar y está identificado como generado por IA.
- La incertidumbre y la abstención son respuestas válidas.
- Pasar los tests de software no equivale a una validación clínica.

## Riesgos específicos

| Riesgo | Medida |
|---|---|
| El médico confía demasiado en la propuesta | Mostrar varias hipótesis y los hallazgos en contra |
| Un caso similar lleva a un diagnóstico erróneo | Mostrar las diferencias, no solo las coincidencias |
| La base de casos está desequilibrada | Informar de su composición; no deducir frecuencias |
| Un caso anterior tiene un diagnóstico incorrecto | Exigir diagnóstico confirmado y registrar cómo se confirmó |
| Imagen deficiente o de otro ojo | Ojo obligatorio; el control de calidad frena fotos oscuras, sin color o chicas, **no las borrosas** (ADR-0009) |
| Una similitud o un vector se lee como diagnóstico | Tipos de salida separados y nivel de validación visible (ADR-0008) |
| La IA atribuye al paciente un dato que no consta | Dato original junto a cada explicación y aviso; no se detecta automáticamente |
| Cita o caso inventado | Verificación automática antes de mostrar la respuesta |
| Resultado tranquilizador en una urgencia | Nunca descartar enfermedad ni aconsejar demorar la atención |
| El modelo omite una urgencia (ya ocurrió con un caso sintético, ADR-0007) | Reglas fijas independientes del modelo; en borrador y apagadas hasta la aprobación de un especialista. Dejan pasar cerca de una de cada tres urgencias inventadas: no bastan solas |

## Revisión médica
El médico puede ver los datos, las imágenes, los casos y las fuentes; aceptar, editar o rechazar; y registrar su decisión.

Hoy, por API (`/assistant/differentials/{run_id}/reviews`) o en la pantalla, apagada por defecto (`DIFFERENTIALS_DRAFT`), y solo sobre diagnósticos diferenciales:
- Cada hipótesis exige una decisión: una omitida no se toma como aceptada.
- La propuesta y las revisiones no se modifican. Para corregirse se agrega otra revisión; la última es la vigente.
- Revisar no crea un caso anterior (RF-26).
- Cada revisión lleva el rol y el número que declara quien la hace, nunca un nombre. **No prueba su identidad**: todavía no hay usuarios.
- El caso inventado que originó la propuesta se guarda con ella; las propuestas anteriores al 2026-12-30 no lo tienen.

## Antes de cualquier uso con pacientes
1. Uso previsto y exclusiones definidos.
2. ADR y revisión de privacidad para datos reales.
3. Derechos sobre los datos y las imágenes confirmados.
4. Evaluación independiente por condición, equipo y población.
5. Revisión por oftalmólogos.
6. Evaluación regulatoria en el país de uso, también como producto comercial.
7. Procedimiento para informar de incidentes y desactivar un modelo.

Un ingeniero no puede aprobar por sí solo la activación clínica.
