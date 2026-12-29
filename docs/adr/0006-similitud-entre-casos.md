# ADR-0006: Similitud entre casos

- Estado: Propuesto. El código ya usa estos valores de forma provisional, solo con casos sintéticos
- Fecha: 2026-12-29
- Resuelve, si se acepta: D-03

## Contexto
MIA-11 debe ordenar casos anteriores combinando datos clínicos y texto (RF-10), y avisar
cuando ninguno se parece (RF-13). Hay 18 casos sintéticos y ningún criterio médico todavía.

## Decisión propuesta
1. La puntuación es una media ponderada de lo que consta en los dos casos:

| Dato | Peso | Parecido nulo a partir de | Se considera alterado |
|---|---|---|---|
| Texto clínico (ADR-0005) | 1,0 | coseno de 0,4 o menos | |
| Presión intraocular | 0,6 | 10 mmHg de diferencia | más de 21 mmHg |
| Excavación papilar | 0,6 | 0,4 de diferencia | 0,6 o más |
| Agudeza visual | 0,4 | 1,0 logMAR de diferencia | 20/40 o peor |
| Edad | 0,2 | 40 años de diferencia | |

2. Si una medida es normal en los dos casos, su peso se reduce a la quinta parte.
3. De cada medida se compara el ojo más afectado, sin importar el lado.
4. Un dato que falta no suma ni resta. El sexo se muestra, pero no puntúa.
5. El diagnóstico, su confirmación, el plan y el resultado nunca participan.
6. Por debajo de 0,6 el caso no se muestra. Si ninguno llega, se avisa.
7. La puntuación no se devuelve: podría leerse como probabilidad de enfermedad.
8. El texto libre se muestra lado a lado, sin clasificarlo como coincidencia o diferencia.

Los vectores se calculan sin instrucción en los dos lados, porque se compara un caso con otro.

## Resultados
Las consultas son sintéticas. Las de ajuste sirvieron para elegir los valores; las de control
se escribieron después de fijarlos y se ejecutaron una vez.

| | Ajuste | Control |
|---|---|---|
| Caso esperado en primer lugar | 8 de 10 | **6 de 8** |
| Avisa bien que no hay similares | 8 de 8 | **5 de 6** |

En las de ajuste, sin umbral, añadir las medidas al texto subió el MRR de 0,74 a 1,00. Con pesos entre
cuatro veces menores y 1,5 veces mayores, se mantuvo entre 0,93 y 1,00.

Fallos del control:
- `cs-02`: no encontró el **cierre angular agudo**, una urgencia. El umbral lo dejó fuera.
- `cs-07`: no encontró los exámenes normales.
- `cn-06`: ante un desprendimiento de retina, no avisó y mostró una coriorretinopatía serosa.

## Límites
- Son muy pocos casos y consultas, todos escritos por una IA y sin revisión médica.
- El sistema no reconoce urgencias. "No hay casos similares" no significa que no haya enfermedad.
- El umbral depende de la base: hay que revisarlo al añadir casos.

## Alternativas
- Solo texto: más simple, pero en la prueba falló en glaucoma, donde deciden las medidas.
- Umbral más bajo: encontraría más casos, a cambio de mostrar más casos que no corresponden.
- Aprender los pesos con datos: no es viable con 18 casos.

## Para aceptarlo
Un oftalmólogo debe revisar pesos, límites de normalidad, umbral y resultados esperados.
Después habrá que escribir consultas de control nuevas, porque las actuales ya se conocen.
