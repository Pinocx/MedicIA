# ADR-0012: ChatGPT y Claude como proveedores externos, con tope de gasto

- Estado: Propuesto. **Programado y apagado. No se probó con los servicios reales ni se gastó nada.**
- Fecha: 2026-12-31
- Relacionado con: ADR-0002, ADR-0007, D-04

## Contexto
`qwen3.8:27b` no alcanza la calidad exigida (12,7 % de datos con error; máximo, 10 %) y tarda de 5 a 9 minutos por caso. El
usuario pidió preparar conectores para ChatGPT y Claude, con un tope de gasto configurable. Son de pago: es una **excepción a la
regla de costo cero** que solo él puede activar.

## Decisión
1. Dos proveedores nuevos en el gateway, `openai` y `anthropic`. Ollama sigue siendo el predeterminado.
2. **Apagados por defecto.** Para enviar algo hacen falta las tres cosas: `AI_EXTERNAL_ENABLED=si`, una clave y
   `AI_MONTHLY_LIMIT_USD` mayor que 0.
3. **Solo casos inventados.** La política no cambia: un caso o una imagen reales se bloquean siempre, y la bibliografía real
   también mientras `BIBLIOGRAPHY_PROCESSING=local`. Los vectores se siguen calculando en este equipo.
4. **El tope se comprueba antes de enviar.** Se calcula lo máximo que podría costar la consulta y se reserva; si no entra en lo que
   queda del mes, no se envía. Al terminar, se reemplaza por lo consumido. Si no se sabe si se cobró, queda contado el máximo.
5. Sin reintentos automáticos: cada uno se cobraría. Un modelo sin precio registrado no se puede usar.
6. No se activa el reemplazo automático de Anthropic, que ante una negativa responde con otro modelo: el registro y las
   evaluaciones no sabrían cuál respondió.
7. La pantalla avisa a qué empresa sale el caso y cuánto se gastó.

## Precios registrados
USD por millón de tokens, de las páginas oficiales de [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) y
[OpenAI](https://developers.openai.com/api/docs/pricing), el 2026-12-31. Están en `app/gateway/external.py`; **si cambian, hay que
actualizarlos ahí**.

| Modelo | Entrada | Salida |
|---|---|---|
| `claude-opus-5-6` | 4 | 20 |
| `claude-sonnet-5-6` | 2 | 10 |
| `claude-haiku-5-5` | 0,10 | 0,50 |
| `gpt-6.3-astra` | 8 | 40 |
| `gpt-6.2-sol` | 2 | 10 |
| `gpt-6.1-terra` | 1 | 5 |
| `gpt-6-luna` | 0,10 | 0,50 |

En OpenAI la entrada se cuenta 1,25 veces, porque puede cobrar así lo que guarda en su caché.

## Datos que salen
- El caso inventado, los casos similares inventados y las instrucciones.
- [OpenAI](https://developers.openai.com/api/docs/guides/your-data) no entrena con lo enviado por la API salvo autorización, y lo
  conserva hasta 30 días para detectar abusos. Se pide `store: false`.
- [Anthropic](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) no entrena con lo conservado sin permiso.
  Opus 5.6 exige conservarlo 30 días.
- El programa confía en que quien carga el caso dice la verdad al marcarlo como inventado, y el detector de datos personales no
  reconoce un nombre suelto. **Con un proveedor externo, ese error ya no se puede deshacer.**

## Límites
- El gasto es un cálculo propio: no incluye impuestos, y la factura la fija el proveedor. Conviene poner también un límite en su
  página. Solo cuenta lo que se envía desde
  esta base de datos.
- El mes empieza el día 1 en hora UTC.
- El proveedor puede cambiar o retirar un modelo, y no publica una huella para comprobarlo.
- No se midió la calidad. Antes de usarlos hay que evaluarlos con el mismo criterio que a los demás.
  La comparación está preparada, sin ejecutar: [evaluación 4](../evaluation/evaluacion-sistema-4.md).
- Con pacientes reales harían falta otro ADR, un contrato y una revisión legal.

## Alternativas
| Opción | Por qué no |
|---|---|
| Las bibliotecas oficiales de cada empresa | Recomendadas por ambas, pero suman dos dependencias y reintentan solas. Se usa una petición directa, como con Ollama. Convendría reconsiderarlo si se necesitan más funciones |
| Confiar solo en el límite de la página del proveedor | No impide pasarse desde aquí, y no queda registrado por consulta |
| Alquilar una GPU | Unos USD 365 por mes encendida, frente a centavos por caso |
