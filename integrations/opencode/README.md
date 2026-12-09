# OpenCode con los tickets de Plane

Conecta [OpenCode](https://opencode.ai), el asistente de programación que corre en la terminal, con el sistema de
tickets. Es para quien programa: le pide cosas a OpenCode y este lee los tickets y el código a la vez.

Queda en **solo lectura**: puede listar, buscar y leer tickets, comentarios y actividad, pero no crear, cambiar ni
borrar nada en Plane.

## Instalar

Cada persona, en su compu y con su propio usuario de Plane. Hace falta tener OpenCode, Python 3, `pipx` y `curl`.
Desde la carpeta del proyecto:

```bash
./integrations/opencode/instalar.sh http://192.168.1.50
```

La dirección es la de Plane en la oficina; en una compu de pruebas, `http://localhost:8000`. El instalador:

1. Instala el servidor MCP oficial de Plane (`plane-mcp-server`) con `pipx`.
2. Copia el filtro de solo lectura a `~/.config/opencode/tickets/`.
3. Agrega el servidor `plane` a `~/.config/opencode/opencode.json`, sin tocar los que ya haya.
4. Suma las reglas de [`AGENTS.md`](AGENTS.md) a `~/.config/opencode/AGENTS.md`, entre marcas, sin pisar lo demás.
5. Pide el token de Plane de esa persona y lo prueba. Se crea en Plane, en la configuración del perfil:
   _Desarrollador → Tokens de acceso personal → Agregar token de acceso_. Queda en
   `~/.config/opencode/tickets/plane-token`, que solo puede leer esa persona, y no en `opencode.json`.

Se puede correr de nuevo para actualizar: no repite lo que ya está ni vuelve a pedir un token que funciona.

## Usar

```bash
opencode
```

Por ejemplo:

- "¿Qué tickets urgentes hay abiertos en TCK?"
- "Leé el TCK-32 y decime dónde puede estar el error en este repo."
- "¿Hubo algún ticket parecido ya resuelto? Fijate los comentarios 'Solución:'."
- "Armame el comentario 'Solución:' para el TCK-32 con lo que cambiamos."

Si algo hay que cambiar en Plane, OpenCode dice qué haría y la persona lo hace.

## En la web: el botón «Pedir solución»

La misma idea, pero sin instalar nada en la compu: en cada ticket de Plane hay un botón arriba de los comentarios. El
tickets-bridge le pasa a OpenCode el ticket, sus comentarios y los casos parecidos, y OpenCode busca en el código y
deja una propuesta como comentario. Se prende en el servidor con el paso 13 de la guía de instalación.

- [`servidor/Dockerfile`](servidor/Dockerfile): OpenCode v2 bajado de su página oficial y comprobado con su suma.
- [`servidor/entrada.sh`](servidor/entrada.sh): arma la copia del código con `git archive` (sin `.env` ni
  `config.yaml`) y levanta `opencode serve` con contraseña. No publica ningún puerto: solo lo ve el tickets-bridge.
- [`bridge/solution.py`](../tickets-bridge/bridge/solution.py): cada pedido es una sesión nueva con permisos para leer
  y buscar nada más (todo lo demás, denegado), que se borra al terminar. Solo lo puede pedir alguien del proyecto,
  desde la página de Plane, y hay un máximo por día.

## Cómo funciona el solo lectura

El servidor MCP de Plane tiene una herramienta por cosa (`workitem`, `workitem_comment`, `label`...) y la acción va
adentro (`list`, `create`, `delete`...). Ni ese servidor ni OpenCode permiten dejar solo las lecturas, así que
[`plane_solo_lectura.py`](plane_solo_lectura.py) se pone en el medio: deja pasar `list`, `retrieve`, `search`, `count`
y otras lecturas, y a todo lo demás le contesta un error sin mandarlo a Plane.

## Tener en cuenta

- **Datos:** el texto de los tickets se manda al modelo de IA que use OpenCode. Para tickets con datos de clientes,
  conviene un proveedor pago y confiable, no los modelos gratis.
- **Cortar el acceso:** borrar el token `opencode` en Plane, en la misma pantalla donde se creó.
- **No conecta:** `opencode mcp list` tiene que mostrar `plane connected`. Si falla, `opencode reload`.

## Tests

```bash
python3 -m pytest integrations/opencode
```
