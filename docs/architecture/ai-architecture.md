# Arquitectura de IA

> Existen las dos búsquedas (secciones 1 y 2), el gateway con su política los diagnósticos diferenciales, solo con texto, y la base para los modelos de imagen, con FLAIR habilitado solo para investigación, con una medición optimista en retinopatía diabética y otra débil en glaucoma (ADR-0009). El resto es diseño pendiente.

Hay cuatro funciones distintas, que se prueban por separado.

## 1. Búsqueda de casos similares
1. Filtrar: solo casos con diagnóstico confirmado y sin datos personales.
2. Comparar los datos estructurados: edad, presión, agudeza, excavación y hallazgos.
3. Comparar el texto clínico mediante embeddings locales.
4. Combinar ambos resultados y excluir el propio caso.
5. Devolver coincidencias, diferencias y diagnóstico confirmado.

La similitud entre imágenes queda para después del MVP y requiere un ADR. Mientras tanto, los hallazgos descriptivos de las imágenes participan como texto.

La similitud solo ordena resultados. No es una probabilidad diagnóstica, y la frecuencia de un diagnóstico en la base no equivale a su frecuencia en la población.

## 2. Búsqueda bibliográfica
Búsqueda híbrida (texto completo y vectores) sobre una jerarquía documento > sección > subsección > fragmento. Se recupera el fragmento junto con el contexto de su sección, siempre con documento y página.

## 3. Análisis de imágenes
- Entrada: imagen, modalidad y ojo.
- Salida: calidad, hallazgos visibles, limitaciones o abstención.
- No genera un diagnóstico: sus hallazgos alimentan el paso siguiente.
- Un modelo multimodal general no está validado para diagnóstico. Sus resultados son experimentales.

### Modelos especializados (ADR-0008, propuesto)

```text
imagen + modalidad + ojo + tarea
        |
        v
política de datos (la misma del gateway)
        |
        v
orquestador  <--- registro de modelos (modalidades, tareas, licencia, versión)
        |
        v
un adaptador por modelo ---> contrato único de salida ---> registro de la ejecución
```

Está en `app/vision/`; el registro es `app/vision/registry.json`. Los modelos corren en `services/vision/`, que no decide cuál se puede usar.

- El orquestador elige por configuración entre los modelos compatibles, disponibles y con licencia válida.
- Ejecuta de a uno; si un modelo falla, los demás continúan. No repite una inferencia ya hecha.
- Comparar varios modelos es solo para investigación: no se votan ni se promedian.
- Características, similitud y clasificación son tipos distintos y no se convierten entre sí.

## 4. Diagnósticos diferenciales
Entrada: caso actual, hallazgos de imagen, casos similares y bibliografía.

Salida estructurada:

```json
{
  "estado": "borrador | abstencion",
  "hipotesis": [
    {
      "diagnostico": "",
      "ojo": "OD | OI | ambos",
      "a_favor": [],
      "en_contra": [],
      "casos_similares": [],
      "citas": []
    }
  ],
  "datos_faltantes": [],
  "limitaciones": [],
  "trazabilidad": {"proveedor": "", "modelo": "", "version_prompt": "", "fecha": ""}
}
```

Existe en `app/assistant/`, solo con texto. Los datos del caso y los casos similares se envían con etiquetas (D1, C1), que son las únicas que admite el formato.

La bibliografía no se envía al modelo. Cuando responde, el sistema busca fuentes por el nombre de cada diagnóstico y las guarda con el caso (`clinical.consultations.citations`). Tratan de la enfermedad: no prueban que el paciente la tenga.

Se rechaza la salida completa si:
- menciona un dato o un caso que no se envió, también dentro de una frase;
- explica un dato con texto propio, en vez de solo señalarlo;
- propone una sola hipótesis, o alguna sin hallazgos a favor o sin un signo esperable que no conste;
- da una probabilidad.

Sin ningún hallazgo del examen, se abstiene sin preguntar al modelo.

**Límite:** estas reglas no comprueban que un dato señalado apoye de verdad ese diagnóstico.

## Gateway y política de datos

| Tipo de dato | Modelo local | Proveedor externo |
|---|---|---|
| Caso o imagen sintéticos | Permitido | Permitido |
| Bibliografía real | Permitido | Bloqueado mientras `BIBLIOGRAPHY_PROCESSING=local` |
| Caso o imagen reales | Bloqueado (ADR-0002) | Bloqueado (ADR-0002) |

Con un proveedor externo, el contexto no puede incluir fragmentos de bibliografía real. Los diagnósticos diferenciales ya no los envían a ningún modelo.

ChatGPT y Claude están programados y **apagados** ([ADR-0012](../adr/0012-proveedores-externos.md)). Antes de cada envío se reserva su costo máximo; si supera el tope mensual, no se envía.

Lo que no figura en la tabla se bloquea. Cada envío se registra antes de hacerse, en `ai.runs` y `ai.run_sources`; de lo bloqueado se guardan el motivo y los tipos de dato, no el contenido.

El texto de documentos y casos se trata como datos, nunca como instrucciones para el modelo.
