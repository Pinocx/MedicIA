# ADR-0003: Alcance único: asistencia al diagnóstico oftalmológico

- Estado: Aceptado
- Fecha: 2026-12-29
- Reemplaza: el alcance de producto del PRD v0.2 y de `docs/futuro/adr/0001-product-and-architecture-baseline.md`

## Contexto
La documentación describía dos proyectos: una plataforma clínica SaaS para varias
especialidades e integrada con historias clínicas electrónicas, y un MVP local de
apoyo al diagnóstico oftalmológico. Ningún documento pedía buscar casos anteriores
similares, que es parte central de la idea.

## Decisión
1. El único objetivo es el de `docs/OBJETIVO.md`.
2. La única especialidad es oftalmología.
3. Las imágenes y los casos anteriores son requisitos centrales del MVP, al mismo
   nivel que la bibliografía.
4. Dermatología, SaaS, multi-tenant, integración EHR/FHIR/DICOM, facturación y
   expansión internacional salen del alcance. Se conservan en `docs/futuro/` como
   referencia, sin valor normativo.
5. El nombre del producto es **Medic IA**.

## Lo que no cambia
- ADR-0001: MVP en Python/FastAPI.
- ADR-0002: casos clínicos solo sintéticos; bibliografía real con procesamiento local.

## Consecuencias
- `register.py` solo admite PDF de bibliografía. Los casos necesitan un cargador propio.
- El esquema de base de datos necesita tablas para casos e imágenes.
- Recuperar algo de `docs/futuro/` requiere un ADR nuevo.
- El paso a casos reales anonimizados requiere un ADR nuevo y revisión de privacidad.
