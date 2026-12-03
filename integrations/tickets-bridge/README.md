# Tickets bridge: triage y asignación automática para Plane

Servicio chico que se conecta a Plane **desde afuera**, usando su API y sus
webhooks. No modifica el código de Plane, así que Plane se puede actualizar
sin romper nada de esto.

Cuando alguien crea un ticket en el proyecto `Tickets`:

1. Plane avisa a este servicio con un webhook firmado.
2. El servicio decide **equipo**, **tipo** y **prioridad**:
   - primero con reglas de palabras clave (`config.yaml`), que funcionan siempre;
   - después, si hay API key de Anthropic, con un agente de IA (Claude) que lee el
     ticket y puede corregir a las reglas.
3. Le pone las etiquetas `Equipo: …` y `Tipo: …`, sube la prioridad si hace falta y
   **lo asigna** a la persona del equipo con mejores habilidades para el pedido y
   menos tickets abiertos. Respeta lo que el autor eligió a mano.
4. Deja un comentario en el ticket explicando por qué decidió eso.
5. Avisa al chat del equipo (Slack, Discord, Google Chat o Mattermost), si está configurado.

También avisa al chat cuando un ticket pasa a un estado "completado".

```
Empleado crea ticket ──▶ Plane ──webhook──▶ tickets-bridge ──API──▶ Plane
                                                  │                  (etiquetas, prioridad,
                                                  ├─▶ Claude (opcional)  responsable, comentario)
                                                  └─▶ Chat del equipo (opcional)
```

## Qué se personaliza y dónde

Todo lo de negocio está en `config.yaml`, sin tocar código:

| Querés cambiar…                         | Editá en `config.yaml`                   |
| --------------------------------------- | ---------------------------------------- |
| Equipos, personas y sus habilidades     | `teams`                                  |
| Cuántos tickets abiertos puede tener c/u | `max_open` de cada persona               |
| Tipos de ticket                          | `categories`                             |
| Palabras que mandan a un equipo/prioridad | `rules`                                 |
| Estados extra del tablero               | `project.states`                         |
| Cuándo avisar al chat                   | `notifications`                          |
| Criterios extra para la IA              | `ai.extra_instructions`                  |

Después de editar, reiniciá el servicio (`docker compose restart`) y, si agregaste
equipos, tipos o estados, corré otra vez el paso 4.

## Puesta en marcha (servidor propio)

Necesitás un servidor Linux con Docker. En los ejemplos, su IP en la red de la
oficina es `192.168.1.50`: reemplazala por la real.

### 1. Instalar Plane

Usá el instalador oficial de la versión Community. Más detalle en
`deployments/cli/community/README.md` de este repo.

```bash
mkdir plane-selfhost && cd plane-selfhost
curl -fsSL -o setup.sh https://github.com/makeplane/plane/releases/latest/download/setup.sh
chmod +x setup.sh
./setup.sh install
```

Antes de arrancarlo, editá `plane-app/plane.env`:

```env
APP_DOMAIN=192.168.1.50
# Permite que Plane mande webhooks a este mismo servidor (por defecto los bloquea
# por seguridad cuando el destino es una IP privada).
WEBHOOK_ALLOWED_IPS=192.168.1.50/32
```

Después corré `./setup.sh start` y entrá a `http://192.168.1.50`.

### 2. Crear el workspace e invitar al equipo

- En el primer ingreso, creá el workspace (por ejemplo `tienda-negocio`). Ese
  nombre corto que aparece en la URL es el `workspace_slug`.
- Invitá a las 10 personas desde *Configuración del workspace → Miembros*.

### 3. Configurar este servicio

```bash
cd integrations/tickets-bridge
cp config.example.yaml config.yaml   # editá equipos, emails y habilidades
cp .env.example .env
```

En `.env` completá:

- `PLANE_BASE_URL=http://192.168.1.50` y `PLANE_WEB_URL=http://192.168.1.50`.
- `PLANE_API_KEY`: en Plane, *Perfil → Configuración → API tokens → Crear*. Usá una
  cuenta **admin**, porque el servicio necesita ver los emails de los miembros.
- `ANTHROPIC_API_KEY` (opcional): habilita el agente de IA. Sin esto, se usan solo
  las reglas.
- `CHAT_WEBHOOK_URL` (opcional): la URL de un webhook entrante de tu chat, y en
  `config.yaml` poné `notifications.kind` con el tipo de chat.

### 4. Crear el proyecto con sus etiquetas y estados

```bash
docker compose run --rm tickets-bridge python -m bridge.bootstrap
```

Crea el proyecto `Tickets` (`TCK`), las etiquetas de equipos y tipos, los estados
extra, y suma a los miembros. Se puede correr las veces que quieras: solo crea
lo que falta. Si avisa que un email no está en el workspace, invitalo y corrélo
de nuevo.

### 5. Levantar el servicio

```bash
docker compose up -d --build
curl http://localhost:8090/health    # {"status":"ok"}
```

### 6. Crear el webhook en Plane

En *Configuración del workspace → Webhooks → Agregar webhook*:

- URL: `http://192.168.1.50:8090/webhooks/plane`
- Eventos: elegí eventos individuales y marcá **Work items** (y Proyectos/Ciclos si después los usás).
- Al guardarlo, Plane muestra un **secret key**: copialo en `PLANE_WEBHOOK_SECRET`
  dentro de `.env` y corré `docker compose up -d` para aplicarlo.

Listo: creá un ticket de prueba como "El checkout de la web no funciona" y en unos
segundos debería aparecer con etiqueta `Equipo: Desarrollo`, prioridad Urgente,
un responsable y el comentario del triage.

## Uso diario

- **Vistas por equipo:** en el proyecto, filtrá por la etiqueta `Equipo: …` y
  guardala como vista. Cada equipo tiene así su propio tablero.
- **Si el triage se equivoca:** cambiá el ticket a mano. El servicio solo actúa
  cuando el ticket se crea y no vuelve a tocarlo.
- **Logs:** `docker compose logs -f tickets-bridge`. En Plane, cada webhook enviado
  queda registrado con su respuesta (en la pantalla del webhook).

## Costos de la IA

El triage hace una sola consulta corta por ticket nuevo, con esfuerzo `low`. Con
el volumen de un equipo de 10 personas, el costo es bajo. Si lo querés aún más
barato, cambiá `ai.model` a `claude-haiku-5-5` en `config.yaml`.

## Desarrollo

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Los tests simulan la API de Plane en memoria (`tests/fake_plane.py`), así que no
hace falta tener Plane corriendo.

### Cómo agregar una integración nueva

- **Otro evento de Plane** (comentarios, ciclos…): agregá el caso en
  `TicketService.handle_event` (`bridge/service.py`) y marcá ese evento en el webhook.
- **Crear tickets desde otro sistema** (un formulario, el e-commerce, un mail):
  usá `PlaneClient.create_work_item` (`bridge/plane_client.py`). El ticket pasa por
  el triage automáticamente, porque Plane dispara el mismo webhook.
- **Otra acción después del triage** (por ejemplo, avisar por mail): agregala al
  final de `TicketService.on_ticket_created`.
