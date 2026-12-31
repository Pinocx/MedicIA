# ADR-0007: Primer proveedor de IA

- Estado: Propuesto. El gateway ya usa esta configuración de forma provisional
- Fecha: 2026-12-29
- Relacionado con: D-04, que sigue abierta

## Contexto
El gateway (MIA-12 y MIA-13) necesita un primer proveedor. Debe costar cero y permitir usar
la bibliografía real, que no puede salir del equipo (ADR-0002). El equipo no tiene GPU dedicada.

## Decisión propuesta
1. El primer proveedor es Ollama, en el mismo equipo. Se rechazan sus modelos remotos.
2. El modelo se elige con `AI_MODEL`. El valor provisional es `qwen3.8:27b`, que admite imágenes.
3. Todo envío pasa por `app.gateway.service.ejecutar`: política, registro, envío y validación.
4. No se implementa ningún proveedor externo todavía. Modificado por el [ADR-0012](0012-proveedores-externos.md): ChatGPT y
   Claude están programados, apagados.

## Mediciones
Una sola ejecución de cada una, con tareas distintas: no sirven para comparar la calidad.

| Modelo | Tamaño | Imágenes | Resultado |
|---|---|---|---|
| `qwen3.8:27b` | 17,7 GB | Sí | 154 s para 150 tokens de salida, 50 de ellos de carga; 1,7 tokens por segundo |
| `qwen2.5:7b` | 4,7 GB | No | 47 s en un resumen corto, con la indexación de libros en marcha |

A 4,3 tokens por segundo de entrada, un contexto de 4000 tokens con casos y citas tardaría
unos 15 minutos solo en leerse con `qwen3.8:27b`.

## Diagnósticos diferenciales con `qwen2.5:7b` (2026-12-30)
Dos consultas sintéticas, dos versiones de las instrucciones, con la indexación en marcha. Entre 5 y
8 minutos por consulta. Lo revisó Claude, no un oftalmólogo.

- El formato se cumplió las 4 veces, y la primera hipótesis coincidió con lo esperado: cierre
  angular agudo y desprendimiento de retina.
- **El razonamiento no es fiable.** Atribuyó al paciente hallazgos que no constan («cuerpo oscuro en
  el limbo», «cefalea del lado izquierdo»), citó casos que no recibió, y llamó exudativo a un
  desprendimiento con desgarro.
- Las menciones a fuentes no enviadas ya se rechazan. Los hallazgos inventados no se detectan.

Conclusión: `qwen2.5:7b` sirve para probar el circuito, no para proponer diagnósticos. Son
muy pocas consultas para medir calidad.

### `qwen2.5:14b`, tres consultas nuevas
Sin la indexación en marcha: de 7 a 8,5 minutos por consulta y 12 GB de memoria. Formato correcto 3/3.

| Caso | Primera hipótesis | Problemas |
|---|---|---|
| Edema macular diabético | Correcta | Da como dato en contra uno que apoya otra enfermedad |
| DMAE neovascular | Correcta | Dice que no consta la deformación visual, que es el motivo de consulta |
| Arteritis de células gigantes | **Incorrecta: no la menciona** | Propone papilitis y neuritis óptica, que son casi lo mismo |

**Tampoco es apto.** Omitir una urgencia es más grave que equivocar el orden, así que los signos de
alarma se separan del modelo: hay un [borrador](../specialties/signos-de-alarma.md), apagado hasta que lo
apruebe un especialista.

### `qwen2.5:14b`, primera consulta del usuario
Caso inventado: visión roja repentina en un ojo, con diabetes e hipertensión, y hemorragias en llama en un solo sector.
Tardó 12,5 minutos con unos 1400 tokens de salida. Lo revisó Claude, no un oftalmólogo.
- La primera hipótesis, oclusión de rama venosa, es coherente con el fondo de ojo descrito.
- Puso una presión normal (18 mmHg) **a favor** de un glaucoma agudo, y dijo que en ese cuadro la visión «suele ser mejor» que 20/50.
- Atribuyó el dolor a un dato que no lo menciona.
- El límite de salida subió de 2048 a 3072 tokens para que una respuesta larga no se corte.

### Versión 3 de las instrucciones (2026-12-30)
En la [evaluación 1](../evaluation/evaluacion-sistema-1.md) `qwen2.5:14b` nombró los 7 diagnósticos esperados, pero un
tercio de sus argumentos tenía errores. Desde la versión 3 **solo señala datos del caso**, a favor y en contra, sin
explicarlos, y nombra signos esperables que no constan. Un dato señalado en las dos listas se muestra solo en contra.
Las propuestas anteriores conservan sus explicaciones y su aviso.

### Versión 4: la bibliografía la busca el sistema (2026-12-30)
Antes se buscaba con los síntomas, se enviaban 4 fragmentos y el modelo elegía cuáles citar. Con los síntomas, la fuente
correcta apareció entre las 8 primeras en 12 de los 14 casos inventados con diagnóstico esperado, a veces en el puesto 7.
Con el **nombre del diagnóstico** apareció entre las 2 primeras en los 14. Por eso ahora el sistema busca 2 fuentes por
cada diagnóstico propuesto, después de la respuesta, y el modelo no recibe bibliografía.
- A favor: citas pertinentes, menos texto para un modelo lento, y ningún fragmento real sale hacia un modelo.
- En contra: el modelo ya no puede apoyarse en los libros para razonar, y una fuente pertinente no prueba el diagnóstico.
- Esa prueba usó los nombres correctos: si el modelo propone algo equivocado, la cita también tratará de eso.
- Decisión automática, según la regla de los 2 minutos: el responsable no estaba disponible.

### `qwen3.8:27b` (2026-12-31)
Al principio no se probó: pesa 17 GB y quedaban 12 libres. Con 18 GB libres y el contexto reducido a 8.192, que alcanza
desde que no se envía bibliografía, funciona: ocupa unos 18 GB y deja 2 libres, sin usar el disco de más. **Con muchos
programas abiertos no entra.** Tarda de 5 a 8 minutos por caso.

En la [evaluación 2](../evaluation/evaluacion-sistema-2.md) nombró primero los 7 diagnósticos esperados y las 3 urgencias, y
se abstuvo cuando debía; `qwen2.5:14b` no nombró dos de esas urgencias. Falló por poco en los datos que señala: 11 % con
error, con un máximo del 10 %. **`qwen2.5:14b` no debe usarse para esta función.**

En la [evaluación 3](../evaluation/evaluacion-sistema-3.md), con 12 casos nuevos y la versión 5, volvió a cumplir todo salvo
eso: 32 de 252 datos y signos con error, el 12,7 %. Se equivoca poco en los datos a favor (4 %) y mucho en los que pone en
contra (30 %) y en los signos que dice que no constan (22 %).

## Límites
- No se evaluó la calidad clínica de ningún modelo, ni su análisis de imágenes.
- La política confía en el tipo de dato que declara el código que llama. Además se buscan datos
  personales en los casos, pero ese detector no reconoce nombres sueltos.

## Alternativas
- Un modelo local más pequeño para el texto y otro para las imágenes: más rápido; falta medir su calidad.
- Un proveedor externo gratuito: más rápido, pero no podría recibir bibliografía real y sus
  condiciones de uso no se han revisado.
- Modelos de retina (RETFound, VisionFM, RET-CLIP): analizan imágenes, no redactan. Podrían sumarse
  como otro proveedor. Sus repositorios indican licencia CC BY-NC 4.0, solo para uso no comercial.

## Para resolver D-04
Hacen falta imágenes de prueba (D-02) y una evaluación de calidad. El uso futuro será comercial: ver ADR-0008.
