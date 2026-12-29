# Guía de implementación para agentes

Las reglas, las restricciones de datos y el orden de prioridad de los documentos están en `CLAUDE.md`. Esta guía solo describe cómo trabajar una historia.

## Antes de empezar
1. Leer `docs/OBJETIVO.md`, `CLAUDE.md` y la historia en `docs/backlog.md`.
2. Comprobar a cuál de los cuatro componentes del objetivo sirve. Si a ninguno, detenerse y avisar.
3. Revisar `docs/architecture/decision-register.md`. Si la bloquea una decisión abierta, proponer el ADR primero.
4. Inspeccionar el código real; no dar por implementado lo que dice un documento.

## Durante el trabajo
1. Proponer un plan breve.
2. Implementar el cambio completo más pequeño.
3. Añadir tests, incluidos los casos que deben rechazarse.
4. Incluir una migración si cambia el esquema.
5. Usar solo casos e imágenes sintéticos.

## Al terminar
1. Ejecutar los tests e informar del resultado real.
2. Actualizar el estado en la hoja de ruta y en `README.md`.
3. Informar de: historia, archivos cambiados, decisiones, tests, riesgos y trabajo pendiente.

Nunca afirmar precisión clínica o cumplimiento regulatorio sin evidencia.
