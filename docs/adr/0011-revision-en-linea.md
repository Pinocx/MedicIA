# ADR-0011: Aplicación aparte para la revisión de un oftalmólogo

- Estado: Propuesto. **Funciona solo en este equipo; no se publicó.**
- Fecha: 2026-12-31

## Contexto
El usuario quiere que un oftalmólogo valide en línea los signos de alarma, los casos y las respuestas de la IA. Medic IA
no tiene usuarios ni contraseñas y solo escucha en este equipo (ADR-0010). Además guarda bibliografía de uso personal, que
no puede salir de aquí (ADR-0002).

## Decisión
1. **Una aplicación separada** (`app/revision/`), no la actual con una contraseña encima. Corre en su propio contenedor, sin
   `.env`, sin el código de la base, los archivos, la IA ni la bibliografía, y en una red desde la que no se llega a ellos.
   Lo que no está adentro no se puede filtrar.
2. **Muestra un solo archivo**, `reports/revision/contenido.json`, que crea `app/tools/review_sheet.py` con una lista cerrada
   de campos. Se niega si un caso no está marcado como inventado. No incluye las citas ni lo que se esperaba de la IA.
3. **Una clave por persona**, creada al azar (100 bits) desde la línea de comandos. Se guarda solo su huella y se puede
   revocar. Como identifica a la persona, no hace falta un nombre de usuario, y ese largo no se adivina probando.
4. Sesión de 12 horas en una cookie `HttpOnly`, `SameSite=Strict` y `Secure`: fuera de este equipo, sin HTTPS no funciona.
5. **Las respuestas van a un archivo SQLite propio**, fuera de la base de Medic IA. Cada cambio agrega una fila, y la base
   impide modificar o borrar. Cada respuesta lleva la huella del contenido: si el contenido cambia, no se mezclan.
6. Los comentarios pasan por el detector de datos personales, que **no reconoce un nombre suelto**. La pantalla lo advierte.

La clave prueba que respondió quien la recibió, no que sea oftalmólogo: eso lo sabe el usuario, que la entrega.

## Alternativas
| Opción | Por qué no |
|---|---|
| Publicar Medic IA con contraseña | Un solo error expondría la base y los libros |
| Un formulario de un servicio externo | Otra cuenta y otras condiciones; no corrige dato por dato; las respuestas quedan afuera |
| Solo el PDF impreso | Sigue disponible y sirve igual; hay que pasar las respuestas a mano |

## Dónde publicarla (consultado el 2026-12-31, sin contratar nada)
| Opción | Costo | A favor | En contra |
|---|---|---|---|
| **Túnel temporal de Cloudflare** | Cero, sin cuenta ni dominio | HTTPS; puede pedir además un código por correo; los datos quedan en esta PC; se corta al cerrarlo | La PC debe estar encendida; la dirección cambia cada vez; sin garantía de servicio; Cloudflare lo ofrece solo para pruebas |
| Tailscale Funnel | Cero en el plan personal | Dirección fija y HTTPS | Exige cuenta; el plan gratis es para uso no comercial, y este proyecto prevé uno comercial |
| Máquina gratuita de Oracle | Cero | Siempre encendida, con disco propio | Exige cuenta; hay que mantener un servidor; su oferta gratuita cambió en 2026, según fuentes de terceros |
| Render o Koyeb, plan gratis | Cero | Simple | Según fuentes de terceros, sin disco permanente: se perderían las respuestas |

**Recomendación:** el túnel temporal, abierto solo durante la revisión y con `--allowed-mail`. Cloudflare descifra el tráfico
al pasar, así que podría verlo; el contenido es inventado y no incluye bibliografía.
Fuente: [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

**Elegido por el usuario el 2026-12-31:** el túnel, por ser gratis, aunque la PC deba quedar encendida. `infrastructure/publicar-revision.ps1`
lo abre en un contenedor que solo ve la aplicación de revisión, exige al menos un correo sin comodines, comprueba desde afuera
que pida el código y lo cierra si no lo pide. Se probó con respuestas simuladas, no con Cloudflare.

## Antes de publicar
- El sí expreso del usuario, también para instalar `cloudflared` y aceptar sus condiciones.
- Leer la pantalla completa una vez.
- Usar el contenedor tal como está, publicando solo el puerto 8090.

## Límites
- No hay límite de intentos ni de tráfico: la clave no se adivina, pero alguien podría saturar el servicio. Por eso conviene
  tenerlo abierto poco tiempo.
- Las respuestas están en el volumen `revisiondata`, que la copia de seguridad actual **no incluye**: hay que exportarlas.
