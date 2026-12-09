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
5. Avisa al chat del equipo (Slack, Discord, Google Chat, Mattermost o Telegram), si está configurado.

También avisa al chat cuando un ticket cambia de responsable o pasa a un estado "completado". Con Telegram, cada persona
puede recibir solo los suyos.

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
| Pasos para los problemas comunes                      | `guides`                                    |
| Criterios extra para la IA                            | `ai.extra_instructions`                     |
| Otros sistemas que pueden crear tickets               | `inbound`                                   |

### Sin tocar archivos: la pantalla de administrar

Las reglas, los equipos, las guías, las respuestas rápidas y los tipos de pedido del formulario también se cambian desde
`http://<servidor>:8090/admin`. Pide la contraseña de `ADMIN_PASSWORD` del `.env`; el usuario puede ser
cualquiera. Si esa variable está vacía, la pantalla no existe.

- Lo que se guarda ahí se aplica en el momento, sin reiniciar, y queda en la base del servicio (`/data`).
- Se revisa con las mismas reglas que `config.yaml`: una regla que apunta a un equipo que no existe no se guarda.
- `config.yaml` sigue siendo la base. "Volver a lo del archivo" borra los cambios de esa parte.
- Los equipos se crean, se renombran y se borran desde ahí. Un equipo nuevo recibe su etiqueta en Plane (`Equipo: <nombre>`)
  y al renombrarlo se renombra esa misma etiqueta, así los tickets que ya la tienen siguen en el equipo. Un equipo
  que usan las reglas o que es el `default_team` no se puede borrar; la etiqueta de uno borrado queda en Plane.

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
equipos, personas, tipos, estados, tiempos o dificultades, corré antes
`docker compose run --rm tickets-bridge python -m bridge.bootstrap`.

## Puesta en marcha

La guía paso a paso, con copias de seguridad, está en [INSTALACION.md](INSTALACION.md).

Para sumar la IA o los avisos al chat, completá en `.env` y reiniciá el servicio:

- `ANTHROPIC_API_KEY`: habilita el agente de IA. Sin esto, se usan solo las reglas.
- `CHAT_WEBHOOK_URL`: la URL de un webhook entrante de tu chat. En `config.yaml` poné también
  `notifications.kind` con el tipo de chat.

### Avisos por Telegram

1. En Telegram, escribile a **@BotFather**, mandá `/newbot` y seguí los pasos. Te da un token: es una contraseña.
2. Poné el token en `.env` (`TELEGRAM_BOT_TOKEN`) y `kind: telegram` en `notifications`, en `config.yaml`.
3. Aplicá los cambios con `docker compose up -d --force-recreate tickets-bridge`.
4. Escribile cualquier cosa al bot: te contesta con tu número. Para usar un grupo, agregalo al grupo y manda el número ahí
   (empieza con `-`).
5. Poné ese número en `TELEGRAM_CHAT_ID`: es el **chat general**. Repetí el paso 3 y probalo con
   `docker compose exec tickets-bridge python -m bridge.notifier`, que sirve también para los otros chats.

Cada instalación necesita su propio bot: si dos usan el mismo token, se roban los mensajes entre sí.

#### Que a cada persona le lleguen solo sus tickets

1. La persona busca el bot en Telegram y toca **Iniciar**. El bot le contesta con su número.
2. Poné ese número junto a su email, en `config.yaml`, y reiniciá con `docker compose restart tickets-bridge`:

   ```yaml
   - { email: ana@tienda.com, telegram_chat_id: "123456789" }
   ```

| Aviso                                            | Se activa con          | A quién le llega                          |
| ------------------------------------------------ | ---------------------- | ----------------------------------------- |
| Ticket nuevo                                     | `created`, `urgent`    | Responsable                               |
| Le pasaron el ticket a otra persona, desde Plane | `assigned`             | La persona nueva                          |
| Comentario nuevo                                 | `commented`            | Responsable, quien lo pidió y mencionados |
| Nadie lo empezó                                  | bloque `reminders`     | Responsable                               |
| Resuelto                                         | `completed`            | Quien lo pidió                            |
| Tus tickets de hoy                               | bloque `daily_summary` | Cada persona con tickets abiertos         |
| Resumen semanal                                  | bloque `weekly_report` | Chat general                              |

Va al chat general si el ticket no tiene responsable, si la persona no tiene `telegram_chat_id` o si Telegram rechaza el
mensaje. Los comentarios y los tickets de hoy son solo por privado. Quien escribe un
comentario o se asigna un ticket a sí mismo no recibe aviso de eso. Los otros chats (Slack, Discord, etc.) usan siempre el
canal general y no avisan comentarios.

Para los comentarios, el webhook de Plane tiene que tener marcado **Work item comments**.

#### Lo que se puede hacer desde Telegram

El código está en `bridge/telegram.py`. Solo le hace caso a quien tiene su `telegram_chat_id` en `config.yaml`.

- **Lo tomo:** te asigna el ticket, en lugar de quien lo tenía, y lo pasa a un estado en curso.
- **Terminado:** lo pasa a un estado terminado.
- **Me trabé:** pregunta si falta un dato (le avisa a quien lo pidió) o si necesitás ayuda (le avisa al equipo) y pone la
  etiqueta `Trabado`. Se va sola cuando alguien contesta, lo toma o se cierra.
- **¿Quedó resuelto?:** al cerrarse un ticket, se lo pregunta a quien lo pidió, salvo que lo haya resuelto esa misma persona.
  "Sigue igual" lo reabre y le avisa al responsable. La respuesta se guarda y suma a **Números**. A quien no tiene
  Telegram se le pregunta en un comentario de Plane que lo nombra, con un link a una página con los dos botones (ver
  _Conformidad_, más abajo).
- **Contestar:** respondé al aviso de un ticket (deslizando el mensaje) y tu texto queda como comentario.
- **Crear un ticket:** escribile al bot por privado. El primer renglón es el título y el resto, el detalle. Antes de crearlo
  pregunta. Si ya hay uno abierto que se parece, lo muestra con un botón para sumarse (ver _¿No es este?_, más abajo). Si
  hay una guía para ese problema o un caso parecido ya resuelto, también los muestra, con un botón "Se resolvió, no crear
  nada" (ver _¿Probaste esto?_).
- **Fotos y archivos:** se adjuntan al ticket, hasta 5 MB cada uno. Pueden ir con el texto o antes, y también al contestar.
- **Vacaciones:** `/ausente 10/12 al 20/12`, `/ausente mañana` o `/ausente hasta el 20/12`. Esos días no te llegan tickets
  nuevos; los que ya tenés siguen a tu nombre. `/volvi` borra lo que avisaste. Se suma a lo que diga `away` en `config.yaml`.

La etiqueta `Trabado` la crea `python -m bridge.bootstrap`. Las fotos necesitan `PLANE_UPLOAD_URL` en `.env` (en el servidor
ya está puesta).

En Plane estos cambios figuran hechos por la cuenta del servicio; un comentario aclara quién fue.

Para ver los tickets de hoy sin esperar: `docker compose exec tickets-bridge python -m bridge.daily` los muestra en la
terminal, y con `--enviar` al final se los manda a cada uno.

### Ver qué avisos manda Plane

[webhook.cool](https://webhook.cool) da una dirección y muestra lo que le llega. Creá un webhook en Plane con esa dirección,
además del que ya usa este servicio, y borralo al terminar. Es una página de terceros: usala solo con tickets inventados.

## Funciones que ayudan después de clasificar

Cada una se configura en su bloque de `config.yaml` y se apaga borrándolo.

| Función                | Qué hace                                                                                                   | Bloque              | Código                                         |
| ---------------------- | ---------------------------------------------------------------------------------------------------------- | ------------------- | ---------------------------------------------- |
| Aprender               | Si corrigen el equipo o el tipo de 2 tickets con una palabra en común, propone agregarla                   | `learning`          | `bridge/learning.py`                           |
| Pedir datos            | Si un error llega con poca información, pregunta lo que falta y pone `Faltan datos`                        | `missing_info`      | `bridge/service.py`                            |
| Ausencias              | Quien está de vacaciones no recibe tickets                                                                 | `away` (persona)    | `bridge/assignment.py`                         |
| Tickets olvidados      | Si nadie lo empieza, pone `Sin atender` y le avisa al responsable; si sigue igual, a todo el equipo        | `reminders`         | `bridge/reminders.py`                          |
| Repetidos              | Si parece el mismo error que otro de estos días, lo dice y se lo da a la misma persona                     | `duplicates`        | `bridge/similarity.py`                         |
| Guías                  | Muestra los pasos que escribió el equipo para ese problema, en el chat y en el ticket                      | `guides`            | `bridge/guidance.py`                           |
| Casos resueltos        | Señala un ticket parecido que ya se resolvió, para ver cómo se hizo                                        | `solved_cases`      | `bridge/guidance.py`                           |
| Respuesta sugerida     | Con IA: si hay casos parecidos con la solución anotada, escribe en el ticket qué probar y cómo resolverlo  | `ai.suggest_reply`  | `bridge/guidance.py`, `bridge/triage.py`       |
| Resumen semanal        | Publica cuántos entraron y se resolvieron, y compara lo estimado con lo que tardó                          | `weekly_report`     | `bridge/report.py`                             |
| Tickets de hoy         | Cada mañana le manda a cada persona sus tickets abiertos y por cuál empezar, por Telegram                  | `daily_summary`     | `bridge/daily.py`                              |
| Tickets que se repiten | Los crea solos cada semana o cada mes. Si el anterior sigue abierto, no crea otro                          | `recurring`         | `bridge/recurring.py`                          |
| Números                | Una página con totales por semana, área, tipo y tema, en el puerto 8090, `/numeros`                        | `dashboard`         | `bridge/dashboard.py`, `bridge/dashboard.html` |
| Formulario             | Una página para pedir algo sin entrar a Plane, con capturas y archivos, en el puerto 8090                  | `form`              | `bridge/form.py`, `bridge/form.html`           |
| ¿No es este?           | Antes de crear un pedido muestra los abiertos que se parecen, para sumarse en vez de repetirlo             | `duplicates`        | `bridge/service.py` (`similar_open`)           |
| ¿Probaste esto?        | Antes de crear un pedido muestra los pasos de la guía y un caso parecido ya resuelto                       | `guides`            | `bridge/service.py` (`help_before_request`)    |
| Tipos de pedido        | El formulario pregunta qué tipo de pedido es y muestra las preguntas de ese tipo                           | `form`              | `bridge/form.py`, `bridge/form.html`           |
| Esperando al cliente   | Con esa etiqueta no hay alertas de olvidado; si la espera se alarga, le recuerda volver a escribir         | `waiting`           | `bridge/reminders.py`                          |
| ¿Cómo lo resolviste?   | Al cerrarse un ticket le pregunta al responsable cómo lo arregló y lo muestra en los parecidos             | `solved_cases`      | `bridge/service.py` (`_ask_resolution`)        |
| Mis pedidos            | Quien pidió algo ve cómo van sus pedidos, en el puerto 8090 (`/mispedidos`) o con `/mispedidos`            | `form`              | `bridge/form.py`, `bridge/pagina.html`         |
| Ayuda                  | Una página con las guías y cómo se resolvieron otros casos, con buscador (`/ayuda`)                        | `form`              | `bridge/form.py`, `bridge/pagina.html`         |
| Aviso si algo se cae   | Si las revisiones fallan varias veces seguidas, avisa al admin por Telegram, y cuando vuelve               | `health`            | `bridge/jobs.py`                               |
| Respuestas rápidas     | Textos ya armados que se eligen con un botón arriba del cuadro de comentarios de Plane                     | `quick_replies`     | `bridge/quick_replies.py`                      |
| Conformidad            | Al resolverse, quien lo pidió dice si quedó bien. Números muestra cuántos quedaron conformes               | (siempre)           | `bridge/feedback.py`, `bridge/feedback.html`   |
| Tiempo límite          | Cada tarjeta del tablero dice cuánto le queda según su prioridad; naranja si queda poco, roja si se pasó   | `board.limits`      | `bridge/board.py`                              |
| Tickets quietos        | La tarjeta que lleva días sin ningún cambio se ve apagada y dice hace cuánto                               | `board.still_after` | `bridge/board.py`                              |
| Pedir solución         | Un botón en el ticket: la IA lee el ticket y el código y deja una propuesta como comentario                | `solution`          | `bridge/solution.py`                           |
| Portadas               | Cada tarjeta del tablero puede tener un color, un degradé o una imagen arriba (menú "⋯" → Cambiar portada) | (siempre)           | `bridge/covers.py`                             |
| Fondo de pantalla      | Cada persona elige un color, un degradé o una foto suya detrás de todo el sistema; solo lo ve ella         | (siempre)           | `bridge/backgrounds.py`                        |

- **Aceptar una palabra:** la propuesta es un ticket. Pasarlo a un estado terminado la acepta y cancelarlo la
  rechaza. Si te arrepentís, volvé a abrirlo. El cambio vale para los tickets siguientes.
- **Guías:** las de `config.example.yaml` son ejemplos; cada equipo tiene que escribir sus pasos. Si ninguna coincide con
  el ticket, no se muestra nada.
- **Casos resueltos:** compara las palabras, no entiende el problema, así que a veces puede errar. Sirve más si al cerrar un
  ticket alguien cuenta en los comentarios cómo lo solucionó.
- **Resumen semanal:** queda como ticket en la columna `Resúmenes` del tablero (`column` en `weekly_report`), asignado a
  los de `to`, así les llega el aviso en Plane. Esa columna cuenta como terminada: no suma trabajo pendiente, y los tickets
  que se cierran nunca van ahí. La crea `python -m bridge.bootstrap`; si falta, el resumen va a la de terminados.
- **Horario:** las alertas y los tiempos del resumen cuentan solo las horas de `work_hours`. El servicio revisa cada
  5 minutos.
- **Memoria:** lo que aprende y lo que necesita para el resumen se guarda en `/data/bridge.db`, en un volumen de Docker.
  Los tickets creados antes de instalar estas funciones no cuentan.
- **Avisos dentro de Plane:** Plane no le avisa a una cuenta de los cambios que hace ella misma. Por eso el token tiene
  que ser de una cuenta aparte, no de alguien del equipo (ver el paso 6 de la instalación).
- **Números:** no pide contraseña, así que muestra solo totales, sin títulos ni personas. Cuenta los tickets que clasificó
  este servicio.
- **Formulario:** no pide contraseña, así que cualquiera en la red de la oficina puede mandar un pedido a nombre de otra
  persona. En Plane el autor es la cuenta del servicio y la persona figura mencionada en la descripción. Acepta hasta 5
  archivos de 5 MB cada uno, elegidos o pegados con Ctrl+V; las fotos se ven en la descripción y todos quedan como
  adjuntos. Muestra los títulos de los pedidos parecidos, así que no lo abras a internet.
- **¿No es este?:** antes de crear un pedido, por el formulario o por Telegram, busca hasta 3 tickets abiertos que se
  parezcan, con la misma `similarity` de `duplicates` (sin ese bloque no busca). Si la persona dice que es uno de esos, no
  se crea otro: su pedido y sus archivos van como comentario en ese ticket, y se le avisa de los comentarios nuevos y de
  cuando se resuelva. La pregunta de si quedó bien sigue siendo solo para quien lo pidió primero. Si no es ninguno, se crea
  como siempre.
- **¿Probaste esto?:** antes de crear un pedido, por el formulario o por Telegram, muestra los pasos de la guía que
  coincide y el ticket parecido ya resuelto, si hay. A quien pide le tocan los pasos de `try_first` de la guía; si la guía
  no tiene, ve los `steps` del equipo. Si con eso se arregló, toca "Se resolvió" y no se crea nada.
- **Tipos de pedido:** en `form.request_types` cada tipo tiene sus preguntas (`label`, `placeholder` de ejemplo y
  `required` si es obligatoria). Las respuestas van al principio del detalle, un renglón cada una, y "Otra cosa" siempre
  está para lo que no encaja. Sin tipos, el formulario es el de siempre.
- **Esperando al cliente:** poné la etiqueta a mano cuando el ticket depende de una respuesta de afuera. Mientras la tenga
  no hay alertas de `reminders`, y en _Tus tickets de hoy_ va al final. Pasadas `remind_after` horas de trabajo (16 son
  casi dos días) le comenta en el ticket y le avisa al responsable, una sola vez. Se va sola cuando comenta alguien que no es el
  responsable o cuando se cierra. Sin el bloque `waiting` no se crea la etiqueta. Si tu `config.yaml` no lo tiene,
  copialo de `config.example.yaml` y corré `python -m bridge.bootstrap`.
- **¿Cómo lo resolviste?:** cuando un ticket pasa a terminado, al responsable le llega por Telegram la pregunta. Si
  responde a ese mensaje, queda como comentario y se guarda. Quien no tiene Telegram puede dejar en Plane un comentario
  que empiece con "Solución:". Desde ahí, cuando aparece ese caso como parecido, se ve "Así se resolvió: …". Se apaga
  con `ask_how: false` en `solved_cases`.
- **Mis pedidos y Ayuda:** son páginas del puerto 8090, enlazadas desde el formulario. Como el formulario, no piden
  contraseña: cualquiera en la red de la oficina puede ver los pedidos de otra persona eligiendo su nombre. En Telegram,
  `/mispedidos` muestra los tuyos. Los cerrados se ven 30 días.
- **Aviso si algo se cae:** cuenta las revisiones de cada 5 minutos que fallaron seguidas. Al llegar a `after_failures`
  avisa una vez a los de `notify` (necesitan `telegram_chat_id`; si no, va al chat general) y otra cuando vuelve a
  andar. El aviso dice qué falló, sin datos de la conexión.
- **Primera respuesta (Números):** cuánto se tarda, en horas de trabajo, desde que entra un ticket hasta el primer
  comentario de alguien que no es quien lo pidió ni alguien que se sumó. Cuenta desde que se instaló esta versión.
- **Respuestas rápidas:** el botón aparece en el cuadro de comentarios solo si hay alguna en `config.yaml`. Plane las pide a
  este servicio en el puerto 8090 de la misma dirección, así que para cambiarlas alcanza con reiniciar el servicio. Al
  elegir una, Plane completa `{nombre}` (quien lo pidió), `{ticket}` (el número), `{titulo}`, `{responsable}` y `{yo}`
  (quien contesta). Si no sabe un dato, deja la palabra entre llaves para que la completes vos.
- **Conformidad:** se pregunta cuando el ticket pasa a un estado terminado y tiene `completed` en `notify_on`. Si se
  vuelve a resolver, se pregunta de nuevo y vale la última respuesta. El link de la página va firmado con
  `PLANE_WEBHOOK_SECRET`, así que nadie puede contestar por otro; sin esa clave no se manda. La dirección sale de
  `PLANE_WEB_URL` con el puerto 8090; si este servicio está en otro lado, ponela en `BRIDGE_WEB_URL`. En Números,
  "Quedaron conformes" dice cuántos contestaron que quedó bien, de todos los que contestaron en esas semanas.

### Cómo probarlas

Los comandos se corren desde la carpeta del `docker-compose.yml` que uses.

1. **Pedir datos:** creá "No anda la web". Aparece un comentario con preguntas y la etiqueta `Faltan datos`.
2. **Repetidos:** creá "El checkout no funciona" y después "No anda el checkout". El segundo señala al primero.
3. **Aprender:** creá "El posnet hace ruido" y "Batería del posnet agotada". En los dos cambiá la etiqueta
   `Equipo: Atención al cliente` por `Equipo: Desarrollo`. Aparece un ticket que pregunta si agregar "posnet": pasalo a Done
   y creá "posnet lento", que va a Desarrollo.
4. **Formulario:** entrá a `http://localhost:8090` (o la IP del servidor) y mandá un pedido con una captura. También se
   abre con el botón "Pedir algo" del inicio de Plane, que usa siempre el puerto 8090 de la misma dirección. Después
   mandá otro con casi el mismo título: antes de crearlo pregunta "¿No es alguno de estos?".
5. **Olvidados:** en `config.yaml` poné `urgent: { first: 0.01, again: 0.05 }` y corré `docker compose restart tickets-bridge`.
   Creá un ticket urgente, esperá un minuto **en horario laboral** y corré
   `docker compose exec tickets-bridge python -m bridge.jobs`. Después volvé a los valores de antes.
6. **Resumen:** `docker compose exec tickets-bridge python -m bridge.report` lo muestra en la terminal, y con `--publicar`
   al final crea el ticket.
7. **Ausencias:** agregale a una persona `away: [{ from: 2026-12-01, to: 2026-12-31 }]` con fechas que incluyan hoy y
   reiniciá el servicio. Los tickets nuevos van a otra persona del equipo.
8. **Respuestas rápidas:** abrí un ticket en Plane y tocá "Respuestas rápidas", arriba del cuadro de comentarios. La de
   ejemplo empieza con "Hola {nombre}": tiene que aparecer el nombre de quien lo pidió.
9. **Conformidad:** que una persona cree un ticket y otra lo pase a Done. A quien lo creó le llega la pregunta por Telegram
   o, si no tiene, un comentario en el ticket con el link. Su respuesta aparece en `/numeros`.
10. **¿Probaste esto?:** en el formulario o por Telegram pedí "Pago rechazado en el pedido 7284". Antes de crearlo
    muestra los pasos de la guía de pagos.
11. **Tipos de pedido:** en el formulario elegí "Problema con un pedido de un cliente": aparecen sus preguntas, y sin el
    número de pedido no deja mandarlo.
12. **Esperando al cliente:** poné la etiqueta en un ticket y comentá con otra cuenta que no sea la del responsable: la
    etiqueta se va.
13. **¿Cómo lo resolviste?:** pasá a Done un ticket de alguien con Telegram y respondé la pregunta que le llega. Después
    pedí algo parecido: aparece "Así se resolvió".
14. **Mis pedidos y Ayuda:** entrá a `http://localhost:8090/mispedidos` y `http://localhost:8090/ayuda`, o mandale
    `/mispedidos` al bot.
15. **Aviso si algo se cae:** poné tu email en `health.notify` con `after_failures: 1`, apagá Plane y corré
    `docker compose exec tickets-bridge python -m bridge.jobs`. Prendelo y corrélo de nuevo: llega que volvió.

## Recibir avisos de otros sistemas

Otro sistema (la tienda, un monitor, un formulario externo) puede crear tickets mandando un webhook. El código está en
`bridge/inbound.py` y cada sistema se configura en el bloque `inbound` de `config.yaml`.

1. Agregá el sistema en `config.yaml` (hay un ejemplo al final de `config.example.yaml`):

   ```yaml
   inbound:
     - name: tienda
       title: "Pago rechazado en el pedido {pedido.numero}"
       description: "Motivo: {motivo}"
       external_id: "{pedido.numero}"
       when: { estado: [rechazado, vencido] }
   ```

2. Poné su clave en `.env`, creada con `openssl rand -hex 32`. Para `tienda` es `INBOUND_TIENDA_KEY`; para `mi-tienda`,
   `INBOUND_MI_TIENDA_KEY`.
3. Aplicá los cambios con `docker compose up -d --force-recreate tickets-bridge`.
4. En el otro sistema, configurá la dirección `http://servidor:8090/webhooks/entrada/tienda` y el encabezado
   `X-Webhook-Key` con esa clave.

Para probarlo sin el otro sistema, desde la carpeta del `.env`:

```bash
curl -X POST http://localhost:8090/webhooks/entrada/tienda \
  -H "X-Webhook-Key: $(grep '^INBOUND_TIENDA_KEY=' .env | cut -d= -f2-)" \
  -H "Content-Type: application/json" \
  -d '{"estado":"rechazado","motivo":"tarjeta vencida","pedido":{"numero":1234}}'
```

| Respuesta  | Qué pasó                                                                           |
| ---------- | ---------------------------------------------------------------------------------- |
| `creado`   | Se creó el ticket. Se clasifica solo, como cualquier otro                          |
| `repetido` | Ya hay un ticket con ese `external_id`                                             |
| `ignorado` | No cumple `when`                                                                   |
| `401`      | La clave está mal o falta en `.env`                                                |
| `404`      | La clave está, pero el sistema no está en `config.yaml`                            |
| `400`      | El aviso no es JSON                                                                |
| `422`      | Al aviso le falta un dato que usan `title` o `external_id`; la respuesta dice cuál |
| `502`      | Plane no aceptó el ticket                                                          |

- El sistema que avisa tiene que mandar JSON y poder agregar un encabezado. Los que firman a su manera (GitHub, Mercado
  Pago) necesitan un poco de código.
- Para recibir avisos de internet hace falta un dominio con HTTPS que deje pasar **solo** `/webhooks/entrada/`: el
  formulario de este mismo puerto no pide contraseña.

## Cómo se ven los tickets en Plane

Esto no lo hace el servicio: son cambios chicos en la web de Plane.

- **Color del equipo:** la tarjeta y la fila toman el color de la etiqueta `Equipo: …`. Para cambiarlo, editá el color de
  esa etiqueta en Plane. Un ticket sin equipo queda sin color.
- **Etiquetas a la vista:** primero los avisos (`Sin atender`, `Faltan datos`), después equipo, tipo, tiempo y dificultad.
  En el tablero se ven todas. En la lista, las que entran (hasta 5) y un `+2` con las que faltan. Un clic las edita.
- **Orden:** los urgentes van arriba. Si alguien elige otro orden en **Display > Order by**, se respeta el suyo.
- **Varios a la vez:** en la lista y en el tablero, marcá un ticket (el cuadrito o clic derecho > Seleccionar) y después
  tocá las tarjetas para sumar más. Abajo aparece una barra para cambiarles el estado, la prioridad o el responsable,
  archivarlos o borrarlos juntos. El estado y el responsable se ofrecen solo si son todos del mismo proyecto; archivar,
  solo los terminados o cancelados; borrar, solo quien administra el proyecto.

| Qué                                   | Archivo                                                                   |
| ------------------------------------- | ------------------------------------------------------------------------- |
| Orden y nombre corto de las etiquetas | `packages/blocks/src/work-item-properties/ticket-labels.ts`               |
| Color de la tarjeta                   | `apps/web/components/issues/issue-layouts/properties/use-team-color.ts`   |
| Cuántas etiquetas se muestran         | `apps/web/components/issues/issue-layouts/properties/label-step-down.tsx` |
| Orden por prioridad                   | `apps/web/store/issue/helpers/default-order.ts`                           |
| Barra de varios a la vez              | `apps/web/components/issues/bulk-operations/root.tsx`                     |
| Variables de las respuestas rápidas   | `apps/web/components/comments/quick-replies.tsx`                          |

Si cambiás los prefijos (`Equipo:`, `Tipo:`…) o los nombres de los avisos en `config.yaml`, cambialos también en
`ticket-labels.ts`.

## Uso diario

- **Vistas por equipo:** en el proyecto, filtrá por la etiqueta `Equipo: …` y
  guardala como vista. Cada equipo tiene así su propio tablero.
- **Si el triage se equivoca:** cambiá la etiqueta y el responsable a mano. El servicio no lo
  vuelve a clasificar y toma nota de la corrección.
- **Muchos tickets juntos:** Plane acepta 60 pedidos por minuto a su API. Si se pasa, el
  servicio espera y reintenta, así que algún ticket puede tardar un minuto en clasificarse.
  Para subirlo, cambiá `API_KEY_RATE_LIMIT` en la configuración de Plane (la instalación de la guía usa 300).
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
- **Crear tickets desde otro sistema:** si puede mandar un webhook, alcanza con configurarlo en `inbound`. Si no (un
  mail, por ejemplo), usá `PlaneClient.create_work_item` (`bridge/plane_client.py`). En los dos casos el ticket pasa por
  el triage automáticamente, porque Plane dispara el mismo webhook.
- **Otra acción después del triage** (por ejemplo, avisar por mail): agregala al
  final de `TicketService.on_ticket_created`.
