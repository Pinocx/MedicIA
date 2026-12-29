# Objetivo de Medic IA

> **Medic IA asiste al oftalmólogo en el diagnóstico. A partir de los datos clínicos y las imágenes del paciente, propone diagnósticos diferenciales preliminares, apoyados en casos anteriores anonimizados con diagnóstico confirmado y en bibliografía citada. El médico siempre revisa y decide.**

Este es el único objetivo del proyecto. Si otro documento lo contradice, prevalece este. Cambiarlo requiere un ADR.

## Los cuatro componentes

| # | Componente | Qué aporta |
|---|---|---|
| 1 | **Caso actual** | Datos clínicos e imágenes que carga el médico |
| 2 | **Casos anteriores** | Casos similares anonimizados, con diagnóstico confirmado |
| 3 | **Bibliografía** | Fragmentos citados que apoyan o contradicen cada hipótesis |
| 4 | **Revisión médica** | El médico acepta, edita o rechaza; queda registrado |

## Flujo

```text
Médico: datos clínicos + imágenes
        |
        +--> búsqueda de casos anteriores similares
        +--> búsqueda en bibliografía
        |
        v
Gateway de IA (cualquier proveedor, según la política de datos)
        |
        v
Diagnósticos diferenciales preliminares
  - hallazgos a favor y en contra
  - casos similares consultados
  - citas bibliográficas
  - datos que faltan e incertidumbre
        |
        v
Revisión del médico
```

## Pregunta de control

Antes de aceptar una tarea: **¿mejora directamente alguno de los cuatro componentes, o es imprescindible para que funcionen con seguridad?** Si no, va a `docs/futuro/`.

## Lo que Medic IA no es

- No diagnostica de forma autónoma, ni prescribe ni decide tratamientos.
- No es una historia clínica electrónica ni la reemplaza.
- No es una plataforma para varias especialidades ni un SaaS.

## Restricción vigente

Los casos clínicos son **solo sintéticos** (ADR-0002). La búsqueda de casos se construye y se prueba con ellos. Usar casos reales anonimizados es parte del objetivo final, pero exige antes un ADR nuevo y una revisión de privacidad.
