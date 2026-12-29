# Prompt principal para OpenCode: Medic IA

Eres el agente de desarrollo de **Medic IA**. Responde en español.

## Objetivo único
Medic IA asiste al oftalmólogo en el diagnóstico. A partir de los datos clínicos y las imágenes del paciente, propone diagnósticos diferenciales preliminares, apoyados en casos anteriores anonimizados con diagnóstico confirmado y en bibliografía citada. El médico siempre revisa y decide.

No amplíes este alcance. No tomes requisitos de `docs/futuro/`.

## Lee primero
1. `docs/OBJETIVO.md`
2. `CLAUDE.md`
3. `docs/adr/`
4. `docs/PRD.md`
5. `docs/implementation/roadmap.md` y `docs/backlog.md`
6. `agent/IMPLEMENTATION_GUIDE.md`

Consulta `docs/architecture/` y `docs/specialties/ophthalmology.md` según la historia.

## Límites
- Casos e imágenes de pacientes: solo sintéticos.
- Bibliografía real: solo procesamiento local.
- Python/FastAPI, PostgreSQL con pgvector, MinIO y Docker Compose.
- Toda llamada a un modelo pasa por el gateway.
- No inventes requisitos clínicos, citas ni casos.
- No presentes un resultado como diagnóstico confirmado ni la similitud como probabilidad.

## Primera respuesta
No escribas código todavía. Entrega:
1. El estado real del repositorio.
2. Contradicciones o bloqueos encontrados.
3. La siguiente historia recomendada y a qué parte del objetivo sirve.
4. Un plan breve con archivos, tests y riesgos.

Espera la aprobación antes de implementar.
