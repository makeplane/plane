<p align="center">
  <img src="apps/web/app/assets/images/cohete-tienda-negocio.gif" alt="Tienda Negocio" width="140">
</p>

# Instalación en el servidor

Esta guía deja el sistema andando en una computadora de la oficina, para que el resto entre
desde el navegador. Calculá una o dos horas, casi todo de espera.

En los ejemplos la IP del servidor es `192.168.1.50`

## Cómo queda armado

- **Plane** usa las imágenes oficiales (v1.5.1). Solo la **web** se compila desde este repo, porque tiene nuestros agregados: los cambios automáticos se ven sin recargar, y las tarjetas muestran el color del equipo y las etiquetas a la vista, ordenadas por prioridad.
- **tickets-bridge** habla con Plane por adentro. El puerto 8090 es para el formulario de pedidos.
- **Está apagado lo que un sistema de tickets no usa**: los tableros públicos (`space`) y la edición de páginas en vivo
  (`live`). Para prenderlos, poné `SPACE_REPLICAS=1` o `LIVE_REPLICAS=1` en `servidor/.env` y corré `docker compose up -d`.
  Las páginas, además, se activan en la configuración del proyecto.

Los archivos de la instalación están en `integrations/tickets-bridge/servidor/`:

| Archivo              | Para qué sirve                                     |
| -------------------- | -------------------------------------------------- |
| `docker-compose.yml` | Junta Plane y el tickets-bridge                    |
| `plane-cambios.yml`  | Lo único que cambia del Plane oficial: nuestra web |
| `preparar.sh`        | Crea la configuración con claves al azar           |
| `backup.sh`          | Hace una copia de seguridad                        |
| `restaurar.sh`       | Vuelve a una copia                                 |

## 1. Preparacion

Se necesita:

- **Linux de 64 bits**
- **8 GB de RAM** y **40 GB de disco libres** como punto de partida. Compilar la web es lo que más memoria pide.
- **IP fija**: reservala en el router para esa computadora. Si la IP cambia, nadie puede entrar.
- **Que no se suspenda** y que se prenda sola si vuelve la luz.

Instalá Git y Docker con la [guía oficial de Docker](https://docs.docker.com/engine/install/ubuntu/).
Después, para usar Docker sin `sudo`:

```bash
sudo usermod -aG docker $USER
```

Cerrá la sesión, volvé a entrar y comprobá que responda:

```bash
docker compose version
```

Para que todo vuelva solo después de un corte de luz, Docker tiene que arrancar con la computadora. Esto lo deja así y
tiene que contestar `enabled`:

```bash
sudo systemctl enable docker && systemctl is-enabled docker
```

Del resto se encarga Docker: cada parte del sistema está configurada para volver a prenderse sola.

## 2. Bajar el proyecto

```bash
git clone https://github.com/GFacundoN/plane-test.git ~/tickets
```

```bash
cd ~/tickets/integrations/tickets-bridge/servidor
```

**Todos los comandos que siguen se corren desde esa carpeta.**

## 3. Crear la configuración

```bash
./preparar.sh 192.168.1.50
```

```bash
cp ../.env.example ../.env && cp ../config.example.yaml ../config.yaml && chmod 600 ../.env
```

Quedan tres archivos que no se suben a GitHub:

| Archivo          | Qué tiene                                     | ¿Lo editás?            |
| ---------------- | --------------------------------------------- | ---------------------- |
| `servidor/.env`  | Dirección y claves internas de Plane          | No hace falta          |
| `../.env`        | Las dos claves que conectan el bridge a Plane | Sí, en los pasos 6 y 8 |
| `../config.yaml` | Equipos, personas, habilidades y reglas       | Sí, en el paso 7       |

No cambies `POSTGRES_PASSWORD` en `servidor/.env` después del primer arranque: la base de datos se crea con esa clave y Plane dejaría de poder entrar.

## 4. Compilar y arrancar

```bash
docker compose build
```

```bash
docker compose up -d
```

La primera vez, crear la base de datos tarda unos 5 minutos. La página abre antes, pero no te deja entrar hasta que termine.
Para ver si está listo:

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://192.168.1.50/api/instances/
```

Cuando responda `200`, seguí (`502` es que todavía está arrancando). Es normal que el tickets-bridge todavía no haga nada: le faltan las claves.

## 5. Crear la cuenta administradora y el workspace

1. Entrá a `http://192.168.1.50/god-mode/` y creá la cuenta. Usá una contraseña larga: si es débil,
   la página puede volver al mismo formulario sin decir por qué. Ahí mismo podés destildar el envío de datos de uso a Plane.
2. Entrá a `http://192.168.1.50` con esa cuenta y creá el workspace con la dirección `tienda-negocio`.
   Si elegís otra, ponela también en `workspace_slug` de `config.yaml`.

## 6. Crear el token

Conviene que el token sea de **una cuenta aparte**, por ejemplo `sistema@tiendanegocio.com` con el nombre "Sistema de
tickets". Plane no le avisa a una cuenta de sus propios cambios: si usás la tuya, a vos no te llegan los avisos.
Registrala, invitala al workspace como **administradora** y entrá con ella.

En la configuración del perfil, sección de tokens de API, creá uno. Copialo en `../.env`:

```env
PLANE_API_KEY=plane_api_...
```

`PLANE_BASE_URL` y `PLANE_WEB_URL` dejalos como están: acá los completa `docker-compose.yml`.

## 7. Sumar a las personas y crear el proyecto

1. En _Configuración del workspace → Miembros_, invitá a cada persona con su email.
2. Plane no manda mails hasta que se configure un servidor de correo en god-mode. Mientras tanto, pasales la
   dirección `http://192.168.1.50`: cada una se registra **con el mismo email** y acepta la invitación.
3. Completá `teams` en `../config.yaml` con esos emails y las habilidades de cada persona.
4. Creá el proyecto, las etiquetas y los estados:

```bash
docker compose run --rm tickets-bridge python -m bridge.bootstrap
```

Si avisa que un email no está en el workspace, es que esa persona todavía no aceptó. Corrélo de nuevo cuando lo haga.

Cuando estén todas adentro, desactivá el registro en god-mode (_Autenticación_) para que no se cree cuentas
cualquiera que esté en la red.

## 8. Conectar el webhook

En _Configuración del workspace → Webhooks → Agregar webhook_:

- **URL:** `http://tickets-bridge.interno:8090/webhooks/plane`. Copiala tal cual: es un nombre que existe solo adentro
  del servidor. Con la IP de la oficina no funciona, porque Plane rechaza un webhook hacia su propia dirección.
- **Eventos:** elegí eventos individuales y marcá **Work items** y **Work item comments** (los comentarios).

Al guardarlo, Plane muestra el _secret key_ una sola vez. Copialo en `../.env`:

```env
PLANE_WEBHOOK_SECRET=plane_wh_...
```

Y aplicá los cambios:

```bash
docker compose up -d --force-recreate tickets-bridge
```

## 9. Probar

Creá un ticket en el proyecto Tickets: **"El checkout de la web no funciona"**. En unos segundos tiene que aparecer con
`Equipo: Desarrollo`, prioridad Urgente, una persona asignada y un comentario que explica por qué.

Si no pasa nada, mirá qué dice el servicio:

```bash
docker compose logs --tail 50 tickets-bridge
```

Las demás funciones (repetidos, alertas, aprendizaje, resumen) se prueban como dice el
[README](integrations/tickets-bridge/README.md#cómo-probarlas).

**Formulario:** pasale al equipo la dirección `http://192.168.1.50:8090`. Sirve para pedir algo sin entrar a Plane.

**Respuestas rápidas:** abrí un ticket y fijate que arriba del cuadro de comentarios esté el botón "Respuestas rápidas". Los
textos se cambian en `quick_replies`, en `../config.yaml`.

## 10. Avisos por Telegram

Es opcional, pero es lo que más se usa: cada persona recibe en el celular sus tickets, con botones para tomarlos,
terminarlos o avisar que se trabó, y puede contestar desde ahí. El servidor necesita salida a internet, pero no hay que
abrir ningún puerto: el servicio le pregunta a Telegram si hay mensajes nuevos.

1. En Telegram, escribile a **@BotFather**, mandá `/newbot` y seguí los pasos. Te da un token, que es una contraseña.
   **Creá un bot nuevo para el servidor:** si la compu de pruebas y el servidor usan el mismo, se roban los mensajes.
2. Ponelo en `../.env`, en `TELEGRAM_BOT_TOKEN`, y en `../config.yaml` poné `kind: telegram` dentro de `notifications`.
3. Aplicá los cambios:

   ```bash
   docker compose up -d --force-recreate tickets-bridge
   ```

4. Armá un grupo de Telegram con el equipo y agregá el bot: contesta con el número del grupo. Ponelo en
   `TELEGRAM_CHAT_ID`, en `../.env`. Ahí van los avisos que no son de nadie en particular.
5. Cada persona busca el bot y toca **Iniciar**: el bot le contesta con su número. Ponelo junto a su email en
   `../config.yaml`, por ejemplo `- { email: ana@tiendanegocio.com, telegram_chat_id: "123456789" }`.
6. Repetí el paso 3 y creá un ticket de prueba asignado a alguien: le tiene que llegar por privado.

Los links de los avisos llevan a `http://192.168.1.50`, así que desde el celular se abren solo conectado al wifi de la
oficina.

## 11. Copias de seguridad

Hacé una a mano para comprobar que anda:

```bash
./backup.sh
```

Guarda en `~/backups-tickets` la base de datos, los adjuntos, lo que aprendió el sistema y la configuración, y borra las copias de más de 14 días.
Tienen claves adentro, así que no las compartas.

Para que se haga sola todos los días a las 3 de la mañana, abrí el programador de tareas con `crontab -e` y agregá:

```
0 3 * * * $HOME/tickets/integrations/tickets-bridge/servidor/backup.sh >> $HOME/backup-tickets.log 2>&1
```

**Copiá esa carpeta también a otro lugar** (otra computadora o un disco externo). Si se rompe el disco del servidor, las
copias que están en ese mismo disco se pierden con él.

Para volver a una copia, que **reemplaza todos los datos actuales**:

```bash
./restaurar.sh ~/backups-tickets/2026-12-10_030000
```

Si el servidor es nuevo, hacé antes los pasos 1 y 2 y recuperá la configuración de la copia en vez de crearla:
`plane.env` va como `servidor/.env`, `bridge.env` como `../.env` y `config.yaml` como `../config.yaml`. Después corré
`docker compose build`, `docker compose up -d` y `./restaurar.sh`.

## 12. OpenCode para quien programa (opcional)

Esto no va en el servidor: lo corre **cada persona de desarrollo en su propia compu**. Conecta
[OpenCode](https://opencode.ai) con los tickets, para pedirle cosas como "leé el TCK-32 y decime dónde está el error"
o "¿hubo algo parecido antes?". Por defecto queda en **solo lectura**. Con `--escritura` al final del comando también
puede crear y cambiar tickets y comentarios, pidiendo el sí antes de cada cambio; borrar y archivar sigue bloqueado. El detalle está en [`integrations/opencode/README.md`](integrations/opencode/README.md).

Antes hace falta tener OpenCode instalado y `pipx` (`sudo apt install pipx`). Desde la carpeta del proyecto:

```bash
./integrations/opencode/instalar.sh http://192.168.1.50
```

Pide el token personal de Plane de esa persona (no el del sistema): en Plane, en la configuración del perfil,
_Desarrollador → Tokens de acceso personal → Agregar token de acceso_. Se puede correr de nuevo para actualizar.

## 13. Botón «Pedir solución» (opcional)

Suma un botón arriba de los comentarios de cada ticket: la IA (OpenCode) lee el ticket, sus comentarios, los casos
parecidos ya resueltos y el código del sistema, y deja una propuesta como comentario. Corre en el servidor, en un
contenedor aparte que **solo puede leer**: no cambia archivos, no corre comandos, no toca Plane y no tiene las claves
(su copia del código sale de git, donde los `.env` y `config.yaml` no están).

En `servidor/.env` agregá estas líneas. Si el `.env` se creó antes de esta versión, `OPENCODE_PASSWORD` no está y se
crea con el primer comando:

```bash
grep -q '^OPENCODE_PASSWORD=' .env || echo "OPENCODE_PASSWORD=$(openssl rand -hex 24)" >> .env
```

```bash
echo "COMPOSE_PROFILES=ia" >> .env
```

En `../config.yaml`, sacale el `#` al bloque `solution:` y elegí el modelo. Los gratis de OpenCode mandan los tickets a
terceros: con datos de clientes conviene uno pago, por ejemplo `anthropic/claude-sonnet-5-5`, con su clave en
`servidor/.env` como `OPENCODE_ANTHROPIC_API_KEY=...`. Después:

```bash
docker compose up -d --build
```

El botón aparece al recargar Plane. Cada pedido tarda entre medio minuto y unos minutos, y hay un máximo por día
(`per_day`). La copia del código se actualiza sola cada vez que se reinicia el contenedor `opencode`.

## Tareas de todos los días

**Cambié `config.yaml` o se sumó una persona.** Hay que corrrer los dos, en este orden:

```bash
docker compose run --rm tickets-bridge python -m bridge.bootstrap
```

```bash
docker compose restart tickets-bridge
```

**Hay cambios nuevos en el repo.** Primero la copia, después la actualización:

```bash
./backup.sh && git pull && docker compose build && docker compose up -d
```

**Quiero frenar todo.** Esto no borra datos:

```bash
docker compose stop
```

Nunca uses `docker compose down -v`:borra la base de datos y los archivos adjuntos.

## Si algo falla

| Qué pasa                                           | Qué revisar                                                                                             |
| -------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Nadie puede entrar                                 | Que el servidor esté prendido y siga con la misma IP. Después, `docker compose ps`                      |
| Entra por otra dirección y no puede iniciar sesión | Usar siempre la dirección que le pasaste a `preparar.sh`                                                |
| Los tickets no se clasifican                       | Los logs del paso 9 y que el webhook siga activo: Plane lo apaga si falla muchas veces seguidas         |
| `401 Unauthorized` en los logs                     | Que `PLANE_WEBHOOK_SECRET` sea el del webhook actual                                                    |
| El ticket queda sin asignar                        | El comentario del ticket dice el motivo. Suele ser `max_open`, `max_difficulty` o alguien que no aceptó |

## Seguridad

Esto está pensado para usarse **solo dentro de la oficina**: la conexión es `http`, sin cifrar. No abras los puertos 80 ni 8090 del
router hacia internet. Si alguien necesita entrar desde su casa, conviene una VPN.
