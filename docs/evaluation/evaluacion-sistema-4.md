# Evaluación del sistema 4: ChatGPT y Claude frente a `qwen3.8:27b`

- Estado: **preparada, sin ejecutar.** No hay resultados. Cuesta dinero y envía los casos inventados fuera de este equipo: requiere
  el sí expreso del usuario, sus claves y un tope mayor que 0 ([ADR-0012](../adr/0012-proveedores-externos.md)).
- Casos: los 12 de la [evaluación 3](evaluacion-sistema-3.md), con la misma versión 5 de las instrucciones. No se cambió nada desde
  entonces, así que la comparación con `qwen3.8:27b` es directa.
- **El criterio se fijó antes de enviar un solo caso.**

## Modelos y costo estimado

| Modelo | 12 casos, estimado |
|---|---|
| `claude-sonnet-5-6` | USD 0,60 |
| `gpt-6.2-sol` | USD 0,60 |
| `claude-opus-5-6` | USD 1,20 |
| `gpt-6.3-astra` | USD 2,30 |
| **Total** | **unos USD 5** |

Supone 4.000 tokens de entrada y 4.000 de salida por caso, contando lo que el modelo piensa; no se midió. El máximo posible, si todas
las respuestas agotaran su límite, ronda los USD 20. Un tope de USD 10 alcanza con margen y corta antes si la estimación falla.

## Criterio
El mismo de la evaluación 3: formato 12/12, urgencias 4/4, esperado en la lista 9/10, abstención 12/12 y hasta el 10 % de datos y
signos con error. Entre los que cumplan, se prefiere el de menos errores; con una diferencia menor de 3 puntos, el más barato: con
unos 250 datos, una diferencia así puede ser casualidad.

## Quién corrige
Los casos los escribió Claude, y también corrigió las evaluaciones anteriores: **no puede ser quien decida** entre Claude y ChatGPT.
El conteo de errores que vale es el del oftalmólogo, sin saber qué modelo dio cada respuesta. Falta programar esa mezcla sin
nombres en la hoja de revisión.

## Cómo se ejecuta
Se usa la copia `medic_ia_restore_check`, para no llenar «Casos guardados». **El tope se cuenta por base de datos**: lo gastado en la
copia no se suma a lo gastado en la principal. Un comando por modelo; si se corta, retoma lo que falta.

```powershell
docker compose exec -e POSTGRES_DB=medic_ia_restore_check -e AI_PROVIDER=anthropic -e AI_MODEL=claude-sonnet-5-6 api python -m app.tools.evaluate_system --casos /data/eval/evaluacion-sistema-3.json --salida /reports/evaluacion-sistema-4-claude-sonnet-5-6.json
```

Conviene empezar por un solo modelo barato: los conectores nunca se probaron con los servicios reales.
