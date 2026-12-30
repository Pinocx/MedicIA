# Especificación clínica: oftalmología

Única especialidad de Medic IA. Este documento define los datos de un caso, tanto actual como anterior. Los contenidos clínicos deben ser revisados por un oftalmólogo.

## Datos del caso

| Grupo | Datos |
|---|---|
| Contexto | Rango de edad, sexo, motivo de consulta, síntomas y evolución |
| Antecedentes | Oculares, sistémicos, familiares, medicación y alergias |
| Función visual | Agudeza visual por ojo y método |
| Presión intraocular | Valor por ojo, en mmHg, y método |
| Examen | Segmento anterior, gonioscopia, fondo de ojo y excavación papilar, por ojo |
| Estudios | OCT, campo visual y otros |
| Imágenes | Modalidad, ojo, fecha relativa y calidad |

Los datos que falten se dejan vacíos. Nunca se deducen.

## Datos adicionales de un caso anterior
- Diagnóstico confirmado, por ojo cuando corresponda.
- Forma de confirmación.
- Indicador de caso sintético.
- Plan y evolución, si se conocen.

El formato exacto está en `services/api/app/cases/schema.py`, y el ejemplo en `data/synthetic/casos/CASO-SYN-0001.json`. El ejemplo no incluye imágenes: su origen es la decisión abierta D-02.

## Imágenes
1. Fotografía de fondo de ojo: primera modalidad.
2. Imágenes de OCT: segunda modalidad.
3. Campo visual: inicialmente como texto o informe.

Otras modalidades (angiografía, lámpara de hendidura, ecografía, ojo externo, resonancia y UBM) están fuera del MVP.

## Condiciones iniciales
- Glaucoma.
- Retinopatía diabética.
- Degeneración macular asociada a la edad.

## Seguridad
- Ningún resultado establece ni descarta por sí solo una enfermedad.
- Los signos de urgencia requieren un protocolo aprobado por un especialista. Hay un [borrador](signos-de-alarma.md), apagado hasta su aprobación.
- Las diferencias de equipo, población y técnica de captura limitan los resultados.
