## Tickets de Tienda Negocio (Plane)

Tenés acceso al sistema de tickets interno por el servidor MCP `plane` (espacio de trabajo `tienda-negocio`,
proyecto `Tickets`, identificador `TCK`). Está en **solo lectura**: podés listar, buscar y leer tickets, comentarios y
actividad, pero no crear, cambiar ni borrar nada. Si algo hay que cambiar en Plane, decí qué harías y la persona lo hace.

Cómo está armado:

- Cada ticket tiene etiquetas que pone solo el sistema: `Equipo: ...` (a qué equipo va), `Tipo: ...`, `Tiempo: ...`
  y `Dificultad: ...`. Las etiquetas `Sin atender`, `Faltan datos`, `Trabado` y `Esperando al cliente` son alertas.
- Las prioridades son Urgente, Alta, Media, Baja y Ninguna.
- Los comentarios que empiezan con "Solución:" cuentan cómo se resolvió un caso: sirven para casos parecidos.

Cuando te pidan trabajar en un ticket (por ejemplo "TCK-32"):

1. Leé el ticket, sus comentarios y su actividad antes de tocar código.
2. Buscá tickets parecidos ya resueltos y fijate si alguno tiene un comentario "Solución:".
3. Al terminar, proponé el texto del comentario para el ticket, empezando con "Solución:", para que la persona lo pegue.

Contestá en español rioplatense.
