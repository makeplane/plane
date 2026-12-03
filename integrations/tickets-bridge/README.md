# Tickets bridge: triage y asignación automática para Plane

Servicio chico que se conecta a Plane **desde afuera**, usando su API y sus
webhooks. No modifica el código de Plane, así que Plane se puede actualizar
sin romper nada de esto.

Cuando alguien crea un ticket en el proyecto `Tickets`:

1. Plane avisa a este servicio con un webhook firmado.
2. El servicio decide **equipo**, **tipo**, **prioridad**, **tiempo
   estimado**, **dificultad** (1 a 5) y **habilidades** necesarias según lo que dice el ticket:
   - primero con reglas de palabras clave (`config.yaml`), que funcionan siempre;
   - después, si hay API key de Anthropic, con un agente de IA (Claude) que lee el
     ticket y puede corregir a las reglas.
3. Le pone las etiquetas `Equipo: …`, `Tipo: …`, `Tiempo: …` y `Dificultad: …`, sube la prioridad si hace falta y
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

| Querés cambiar…                                       | Editá en `config.yaml`                      |
| ----------------------------------------------------- | ------------------------------------------- |
| Equipos, personas y sus habilidades                   | `teams`                                     |
| Cuántos tickets abiertos puede tener c/u              | `max_open` de cada persona                  |
| Tipos de ticket                                       | `categories`                                |
| Palabras que definen equipo, tipo, prioridad o tiempo | `rules`                                     |
| Opciones de tiempo estimado                           | `estimates`                                 |
| Niveles de dificultad                                 | `difficulties`                              |
| Tiempo y dificultad habituales de cada tipo           | `estimate` y `difficulty` de cada categoría |
| Hasta qué dificultad recibe cada persona              | `max_difficulty` de cada persona            |
| Prioridad de lo fácil y corto                         | `quick_tasks`                               |
| Estados extra del tablero                             | `project.states`                            |
| Cuándo avisar al chat                                 | `notifications`                             |
| Criterios extra para la IA                            | `ai.extra_instructions`                     |

### Cómo deciden las reglas

Ejemplo: "el cliente 123 no le funciona la pagina".

| Decisión    | Cómo se elige                                                     | En el ejemplo                                                              |
| ----------- | ----------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Equipo      | Cada palabra es un voto; si empatan, gana la regla de más arriba  | "página" vota a Desarrollo y "cliente" a Atención: empate, gana Desarrollo |
| Tipo        | Igual que el equipo                                               | "no funciona" → Error                                                      |
| Prioridad   | La más alta entre las reglas que coinciden                        | "no funciona" → Alta                                                       |
| Tiempo      | El más largo entre las reglas; si ninguna coincide, el del tipo   | Ninguna regla de tiempo coincide → el de Error: 1 día                      |
| Dificultad  | La más alta entre las reglas; si ninguna coincide, la del tipo    | Ninguna regla de dificultad coincide → la de Error: 3                      |
| Habilidades | Se suman las de todas las reglas, si alguien del equipo las tiene | "página" → frontend                                                        |

Si ninguna regla define la prioridad y el ticket es fácil y corto (`quick_tasks`), pasa a
Alta para resolverlo rápido.

**A quién se asigna:** dentro del equipo se descarta a quien llegó a su `max_open` o tiene un
`max_difficulty` menor a la dificultad del ticket. Del resto, va primero quien tenga más
habilidades de las buscadas y, si empatan, menos tickets abiertos. Si no queda nadie, el
ticket queda sin asignar y el comentario lo avisa.

No importan mayúsculas, tildes ni plurales simples, y "no funciona" también encuentra
"no le funciona". Una frase larga tapa a las palabras que contiene: "no es urgente" no
cuenta como "urgente".

El tiempo va como etiqueta y no en el campo "Estimación" de Plane, porque la API pública
de Plane todavía no permite usar ese campo. Si el autor ya eligió una etiqueta
`Tiempo: …` o `Dificultad: …`, se respeta.

Los tiempos y las dificultades son un punto de partida, no una medición. Ajustalos cuando vean cuánto
tarda de verdad cada tipo de ticket.

Después de editar, reiniciá el servicio (`docker compose restart`) y, si agregaste
equipos, tipos, estados, tiempos o dificultades, corré otra vez el paso 4.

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
- Invitá a las 10 personas desde _Configuración del workspace → Miembros_.

### 3. Configurar este servicio

```bash
cd integrations/tickets-bridge
cp config.example.yaml config.yaml   # editá equipos, emails y habilidades
cp .env.example .env
```

En `.env` completá:

- `PLANE_BASE_URL=http://192.168.1.50` y `PLANE_WEB_URL=http://192.168.1.50`.
- `PLANE_API_KEY`: en Plane, _Perfil → Configuración → API tokens → Crear_. Usá una
  cuenta **admin**, porque el servicio necesita ver los emails de los miembros.
- `ANTHROPIC_API_KEY` (opcional): habilita el agente de IA. Sin esto, se usan solo
  las reglas.
- `CHAT_WEBHOOK_URL` (opcional): la URL de un webhook entrante de tu chat, y en
  `config.yaml` poné `notifications.kind` con el tipo de chat.

### 4. Crear el proyecto con sus etiquetas y estados

```bash
docker compose run --rm tickets-bridge python -m bridge.bootstrap
```

Crea el proyecto `Tickets` (`TCK`), las etiquetas de equipos, tipos, tiempos y
dificultades, los estados extra, y suma a los miembros. Se puede correr las veces que quieras: solo crea
lo que falta. Si avisa que un email no está en el workspace, invitalo y corrélo
de nuevo.

### 5. Levantar el servicio

```bash
docker compose up -d --build
curl http://localhost:8090/health    # {"status":"ok"}
```

### 6. Crear el webhook en Plane

En _Configuración del workspace → Webhooks → Agregar webhook_:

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
- **Muchos tickets juntos:** Plane acepta 60 pedidos por minuto a su API. Si se pasa, el
  servicio espera y reintenta, así que algún ticket puede tardar un minuto en clasificarse.
  Para subirlo, cambiá `API_KEY_RATE_LIMIT` en `plane.env`.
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
