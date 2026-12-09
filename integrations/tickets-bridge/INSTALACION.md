# Instalación en el servidor

Esta guía deja el sistema de tickets andando en una computadora de la oficina, para que el resto entre desde el
navegador. Cada bloque gris es un comando: **copialo entero, pegalo en la terminal y apretá Enter**. Calculá una o dos
horas, casi todo de espera.

Al final vas a tener:

- **Plane** en `http://<ip-del-servidor>`: el tablero, los tickets, el tutorial y la guía de uso en PDF (Ayuda).
- **El enlace rápido** en `http://<ip-del-servidor>:8090`: para pedir algo sin entrar a Plane.
- **La clasificación y asignación automática**, los avisos por Telegram y, si querés, la IA.

En los ejemplos la IP del servidor es `127.0.0.1`. Esa dirección solo funciona desde la misma computadora del
servidor: para que entren las demás computadoras y los celulares, donde aparezca poné la IP de la red (la del paso
1.5).

## Antes de empezar

Se necesita:

- Una computadora con **Ubuntu 22.04 o 24.04**, **Linux Mint 21 o 22** o **Debian 12**, de 64 bits.
- **8 GB de RAM** y **40 GB de disco libres**. Compilar la web es lo que más memoria pide.
- **Internet**, para bajar el sistema y para Telegram.
- Saber **la contraseña de tu usuario de Linux**: los comandos con `sudo` la piden. Mientras la escribís no se ve
  nada; es normal.

Para abrir la terminal: **Ctrl + Alt + T**. Para pegar en la terminal: **Ctrl + Shift + V**.

Todas las claves que vas a cargar están resumidas en [Claves: qué es cada una](#claves-qué-es-cada-una).

## 1. Preparar la computadora

### 1.1 Qué Linux tenés

```bash
grep -E '^(PRETTY_NAME|ID)=' /etc/os-release
```

- Si dice **ubuntu** o **linuxmint**, seguí los comandos marcados _Ubuntu o Linux Mint_.
- Si dice **debian**, seguí los marcados _Debian_.

En **Debian**, si al usar `sudo` dice que tu usuario _no está en el archivo sudoers_, dale permiso con la contraseña de
root (la que se puso al instalar Debian), y después **cerrá la sesión y volvé a entrar**:

```bash
su -c "/usr/sbin/usermod -aG sudo $USER"
```

Si ya instalaste Docker antes con otra guía, o tenés **Docker Desktop**, desinstalalo primero: en un servidor se usa
el Docker de abajo.

### 1.2 Git y programas básicos

Git baja el sistema desde GitHub; el resto lo usan los pasos de la guía. Es igual en Ubuntu, Linux Mint y Debian:

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl git openssl nano
```

Tiene que mostrar la versión de git:

```bash
git --version
```

### 1.3 Docker

Es lo que corre todo el sistema. Los comandos son los de la guía oficial de Docker para
[Ubuntu](https://docs.docker.com/engine/install/ubuntu/) y [Debian](https://docs.docker.com/engine/install/debian/).

**Primero, la llave de Docker.** _Ubuntu o Linux Mint:_

```bash
sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
```

_Debian:_

```bash
sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
```

**Después, de dónde se baja.** _Ubuntu o Linux Mint:_

```bash
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
```

_Debian:_

```bash
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
```

**Por último, instalarlo.** Igual en los tres:

```bash
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Tiene que mostrar la versión, aunque todavía pida `sudo`:

```bash
sudo docker --version && sudo docker compose version
```

Para usar Docker sin `sudo`:

```bash
sudo usermod -aG docker $USER
```

**Cerrá la sesión de Linux y volvé a entrar** (o reiniciá). Después, esto tiene que mostrar la versión, sin errores:

```bash
docker compose version
```

Si dice _permission denied_, es que no cerraste la sesión.

### 1.4 Que todo vuelva solo después de un corte de luz

Docker arranca con la computadora (tiene que contestar `enabled`):

```bash
sudo systemctl enable docker && systemctl is-enabled docker
```

Que la computadora no se suspenda nunca:

```bash
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

Además, en la BIOS de la computadora activá que se prenda sola al volver la luz (suele llamarse _AC Power Recovery_ o
_Restore on AC Power Loss_). Cada parte del sistema está configurada para volver a prenderse sola.

### 1.5 IP fija

Para ver la IP de la computadora:

```bash
hostname -I | awk '{print $1}'
```

Entrá al router y **reservá esa IP** para esta computadora (suele estar en _DHCP → Reserva de direcciones_). Si la IP
cambia, nadie puede entrar al sistema.

### 1.6 Firewall

Si Ubuntu tiene el firewall prendido, hay que abrir la web (80) y el enlace rápido (8090) a la red de la oficina. Si
el firewall está apagado, el comando no hace nada:

```bash
sudo ufw status | grep -q "Status: active" && sudo ufw allow 80/tcp && sudo ufw allow 8090/tcp; echo listo
```

## 2. Bajar el proyecto

```bash
git clone https://github.com/GFacundoN/plane-test.git ~/tickets
```

```bash
cd ~/tickets/integrations/tickets-bridge/servidor
```

**Todos los comandos que siguen se corren desde esa carpeta.** Si cerrás la terminal, volvé a correr el `cd` de
arriba antes de seguir.

## 3. Crear la configuración

Esto crea las claves internas de Plane al azar. Usa la IP de la computadora; si te sale otra que la del paso 1.5,
escribila a mano en lugar de `$(hostname -I | awk '{print $1}')`:

```bash
./preparar.sh "$(hostname -I | awk '{print $1}')"
```

Las copias de los archivos de ejemplo, cerradas para que solo las lea tu usuario:

```bash
cp ../.env.example ../.env && cp ../config.example.yaml ../config.yaml && chmod 600 ../.env .env
```

Y la contraseña de la pantalla de administración (`/admin`, donde se cambian reglas y equipos sin tocar archivos).
**Anotala**: se muestra una sola vez.

```bash
./clave.sh ADMIN_PASSWORD --azar
```

Quedan tres archivos que no se suben a GitHub:

| Archivo          | Qué tiene                                   | ¿Lo editás?                  |
| ---------------- | ------------------------------------------- | ---------------------------- |
| `servidor/.env`  | La dirección y las claves internas de Plane | No                           |
| `../.env`        | Las claves del servicio de tickets          | Sí, con `./clave.sh` (abajo) |
| `../config.yaml` | Equipos, personas, habilidades y reglas     | Sí, en el paso 7             |

> **No cambies `POSTGRES_PASSWORD`** en `servidor/.env` después del primer arranque: la base de datos se crea con esa
> clave y Plane dejaría de poder entrar.

## 4. Compilar y arrancar

Compilar tarda entre 15 y 40 minutos la primera vez. Dejalo terminar aunque parezca quieto:

```bash
docker compose build
```

```bash
docker compose up -d
```

La primera vez, crear la base de datos tarda unos 5 minutos más. Esto espera solo y avisa cuando Plane está listo:

```bash
until [ "$(curl -s -o /dev/null -w '%{http_code}' "http://$(grep '^APP_DOMAIN=' .env | cut -d= -f2)/api/instances/")" = 200 ]; do echo "arrancando..."; sleep 15; done; echo "Plane está listo"
```

Es normal que el servicio de tickets todavía no haga nada: le faltan las claves de los pasos 6 y 8.

## 5. Crear la cuenta administradora y el workspace

1. En el navegador, entrá a `http://127.0.0.1/god-mode/` y creá la cuenta administradora. Usá una contraseña
   larga: si es débil, la página vuelve al mismo formulario sin decir por qué. Ahí mismo podés destildar el envío de
   datos de uso a Plane.
2. Entrá a `http://127.0.0.1` con esa cuenta y creá el workspace con la dirección **`tienda-negocio`**. Si elegís
   otra, cambiala también en `workspace_slug`, en `../config.yaml`.

> Entrá siempre con la IP (`http://127.0.0.1`), no con `localhost` ni con el nombre de la computadora: la sesión,
> los avisos y los botones de la IA y del fondo de pantalla dependen de esa dirección.

## 6. El token del sistema

El servicio de tickets entra a Plane con un token. Conviene que sea de **una cuenta aparte**, por ejemplo
`sistema@tiendanegocio.com` con el nombre "Sistema de tickets": Plane no le avisa a una cuenta de sus propios cambios, y
si usás la tuya no te llegan los avisos.

1. Abrí una ventana de incógnito, entrá a `http://127.0.0.1` y registrá esa cuenta.
2. Con la cuenta administradora, invitala al workspace como **Admin** (_Configuración del workspace → Miembros_) y
   aceptá la invitación desde la ventana de incógnito.
3. Con la cuenta del sistema: _foto de perfil → Configuración → Desarrollador → Tokens de acceso personal → Agregar token de acceso_.
   Ponele un nombre, sin vencimiento, y copiá el token (empieza con `plane_api_`).
4. Cargalo (pegalo cuando lo pida; no se ve mientras lo pegás):

```bash
./clave.sh PLANE_API_KEY
```

## 7. Sumar a las personas y crear el proyecto

1. Con la cuenta administradora, en _Configuración del workspace → Miembros_, invitá a cada persona con su email.
2. Plane no manda mails hasta que se configure un servidor de correo en god-mode. Pasales la dirección
   `http://127.0.0.1`: cada una se registra **con el mismo email** y acepta la invitación.
3. Poné los equipos y las personas en `../config.yaml`:

```bash
nano ../config.yaml
```

Bajá hasta `teams:` y cambiá los emails de ejemplo (`dev1@tiendanegocio.com`, `atc1@...`, `mkt1@...`) por los de
verdad. Cada persona es un renglón:

```yaml
- { email: ana@tiendanegocio.com, skills: [frontend, web], max_open: 8 }
```

- `skills`: en qué es buena. Se escriben igual que en las reglas.
- `max_open`: con cuántos tickets abiertos deja de recibir nuevos.
- `max_difficulty` (opcional): hasta qué dificultad recibe, de 1 a 5.

Sobra alguien de ejemplo: borrá su renglón. Para guardar: **Ctrl + O**, **Enter**, y para salir **Ctrl + X**.

4. Creá el proyecto Tickets, las etiquetas y los estados:

```bash
docker compose run --rm tickets-bridge python -m bridge.bootstrap
```

Si avisa que un email no está en el workspace, esa persona todavía no aceptó. Corrélo de nuevo cuando lo haga: no
repite lo que ya está.

5. Cuando estén todas adentro, en god-mode (_Autenticación_) desactivá el registro de cuentas nuevas, para que no se
   cree una cuenta cualquiera que esté en la red.

## 8. Conectar el webhook

Así Plane le avisa al servicio cada vez que se crea o cambia un ticket. Con la cuenta administradora, en
_Configuración del workspace → Webhooks → Agregar webhook_:

- **URL** (copiala tal cual; es un nombre que existe solo adentro del servidor, con la IP no anda):

  ```
  http://tickets-bridge.interno:8090/webhooks/plane
  ```

- **Eventos:** elegí eventos individuales y marcá **Work items** y **Work item comments**.

Al guardarlo, Plane muestra el _secret key_ **una sola vez**. Copialo y cargalo:

```bash
./clave.sh PLANE_WEBHOOK_SECRET
```

Aplicá las claves nuevas:

```bash
docker compose up -d --force-recreate tickets-bridge
```

## 9. Revisar y probar

Esto revisa archivos, claves, contenedores y que el token entre a Plane, sin mostrar ninguna clave:

```bash
./revisar.sh
```

Tiene que terminar en **Todo en orden**. Cada `FALTA` dice qué arreglar y en qué paso.

Después, la prueba de verdad: creá un ticket en el proyecto Tickets con el título **"El checkout de la web no
funciona"**. En unos segundos tiene que aparecer con `Equipo: Desarrollo`, prioridad Urgente, una persona asignada y
un comentario que explica por qué. Si no pasa nada:

```bash
docker compose logs --tail 50 tickets-bridge
```

Para revisar también:

- **Enlace rápido:** `http://127.0.0.1:8090` tiene que abrir el formulario para pedir algo.
- **Administración:** `http://127.0.0.1:8090/admin` pide usuario (cualquiera) y la contraseña del paso 3.
- **Ayuda:** en Plane, el botón **?** de arriba a la derecha tiene **Tutorial** y **Documentación** (la guía en PDF).
- **Respuestas rápidas:** abrí un ticket; arriba del cuadro de comentarios tiene que estar el botón.

Las demás funciones (repetidos, alertas, aprendizaje, resumen) se prueban como dice el
[README](README.md#cómo-probarlas).

## 10. Avisos por Telegram (opcional, recomendado)

Cada persona recibe en el celular sus tickets, con botones para tomarlos, terminarlos o avisar que se trabó, y puede
contestar y crear tickets desde ahí. No hay que abrir ningún puerto.

1. En Telegram, escribile a **@BotFather**, mandá `/newbot` y seguí los pasos. Al final te da un token.
   **Creá un bot nuevo para el servidor**: si dos instalaciones usan el mismo bot, se roban los mensajes.
2. Cargá el token:

```bash
./clave.sh TELEGRAM_BOT_TOKEN
```

3. Prendé Telegram en la configuración y aplicá los cambios:

```bash
sed -i 's/^  kind: none/  kind: telegram/' ../config.yaml && docker compose up -d --force-recreate tickets-bridge
```

4. Armá un grupo de Telegram con el equipo y agregá el bot. En el grupo mandá `/start`: el bot contesta con un número que
   empieza con `-`. Es el **chat general**, donde van los avisos que no son de nadie en particular. Cargalo:

```bash
./clave.sh TELEGRAM_CHAT_ID
```

5. Cada persona busca el bot y toca **Iniciar**: el bot le contesta con su número. Agregalo en su renglón de
   `../config.yaml` (`nano ../config.yaml`), así:

```yaml
- { email: ana@tiendanegocio.com, skills: [frontend, web], max_open: 8, telegram_chat_id: "123456789" }
```

6. Aplicá los cambios y mandá un mensaje de prueba al chat general:

```bash
docker compose up -d --force-recreate tickets-bridge && docker compose exec tickets-bridge python -m bridge.notifier
```

Los links de los avisos llevan a `http://127.0.0.1`: desde el celular se abren conectado al wifi de la oficina.

## 11. IA que clasifica los tickets (opcional)

Sin esto, los tickets se clasifican solo con las reglas de palabras, que funcionan bien. Con una clave de Anthropic,
además, la IA lee cada ticket y puede corregir a las reglas, y sugiere respuestas a partir de casos ya resueltos.

1. Creá una clave en [console.anthropic.com](https://console.anthropic.com) (_API Keys_). Se paga por uso: un ticket
   cuesta centavos.
2. Cargala y aplicá:

```bash
./clave.sh ANTHROPIC_API_KEY
```

```bash
docker compose up -d --force-recreate tickets-bridge
```

## 12. Botón «Pedir solución» (opcional)

Suma un botón arriba de los comentarios de cada ticket: la IA (OpenCode) lee el ticket, sus comentarios, los casos
parecidos ya resueltos y el código del sistema, y deja una propuesta como comentario. Corre en un contenedor aparte
que **solo puede leer**: no cambia archivos, no corre comandos, no toca Plane y no tiene las claves.

1. Prenderlo (el primer comando crea la clave interna si la instalación es de antes de esta versión):

```bash
grep -q '^OPENCODE_PASSWORD=.' .env || echo "OPENCODE_PASSWORD=$(openssl rand -hex 24)" >> .env
```

```bash
grep -q '^COMPOSE_PROFILES=' .env || echo "COMPOSE_PROFILES=ia" >> .env
```

2. Elegir el modelo. El gratis de OpenCode manda los tickets a terceros: **con datos de clientes, usá uno pago**.

**Opción A, pago (recomendado):** Claude, con una clave de Anthropic (puede ser la misma del paso 11):

```bash
grep -q '^solution:' ../config.yaml || printf '\nsolution:\n  model: anthropic/claude-sonnet-5-5\n  per_day: 20\n  minutes: 10\n' >> ../config.yaml
```

```bash
./clave.sh OPENCODE_ANTHROPIC_API_KEY --servidor
```

**Opción B, gratis (solo para probar):**

```bash
grep -q '^solution:' ../config.yaml || printf '\nsolution:\n  model: opencode/deepseek-v4.1-flash-free\n  per_day: 20\n  minutes: 10\n' >> ../config.yaml
```

3. Compilar y arrancar:

```bash
docker compose up -d --build
```

El botón aparece al recargar Plane. Cada pedido tarda entre medio minuto y unos minutos, y hay un máximo por día
(`per_day`). La copia del código se actualiza sola cada vez que se reinicia el contenedor `opencode`.

## 13. Copias de seguridad

Hacé una a mano para comprobar que anda:

```bash
./backup.sh
```

Guarda en `~/backups-tickets` la base de datos, los adjuntos, lo que aprendió el sistema y la configuración, y borra
las copias de más de 14 días. **Tienen claves adentro**: no las compartas.

Que se haga sola todos los días a las 3 de la mañana:

```bash
(crontab -l 2>/dev/null | grep -v backup-tickets; echo "0 3 * * * $HOME/tickets/integrations/tickets-bridge/servidor/backup.sh >> $HOME/backup-tickets.log 2>&1") | crontab - && crontab -l | grep backup
```

**Copiá esa carpeta también a otro lugar** (otra computadora o un disco externo). Si se rompe el disco del servidor,
las copias que están en ese mismo disco se pierden con él.

Para volver a una copia, que **reemplaza todos los datos actuales** (cambiá la fecha por la de la copia):

```bash
./restaurar.sh ~/backups-tickets/2026-12-10_030000
```

Si el servidor es nuevo, hacé antes los pasos 1 y 2 y recuperá la configuración de la copia en vez de crearla:
`plane.env` va como `servidor/.env`, `bridge.env` como `../.env` y `config.yaml` como `../config.yaml`. Después corré
`docker compose build`, `docker compose up -d` y `./restaurar.sh`.

## 14. OpenCode para quien programa (opcional)

Esto no va en el servidor: lo corre **cada persona de desarrollo en su propia compu**. Conecta
[OpenCode](https://opencode.ai) con los tickets, para pedirle cosas como "leé el TCK-32 y decime dónde está el error".
Por defecto queda en **solo lectura**; con `--escritura` también crea y cambia tickets, pidiendo el sí antes de cada
cambio. El detalle está en [`integrations/opencode/README.md`](../opencode/README.md).

1. Instalá OpenCode y `pipx`:

```bash
curl -fsSL https://opencode.ai/install | bash && sudo apt-get install -y pipx
```

2. Desde la carpeta del proyecto, en esa compu:

```bash
./integrations/opencode/instalar.sh http://127.0.0.1
```

Pide el token personal de Plane **de esa persona** (no el del sistema): _foto de perfil → Configuración → Desarrollador →
Tokens de acceso personal → Agregar token de acceso_. Se puede correr de nuevo para actualizar.

## 15. Lo que ve cada persona la primera vez

No hay que configurar nada:

- Al entrar por primera vez, se abre solo el **tutorial**, que muestra cada parte de la pantalla. Se repite desde
  **Ayuda (?) → Tutorial**.
- **Ayuda → Documentación** abre la guía de uso en PDF: crear, ordenar, asignar y comentar tickets desde Plane,
  Telegram o el enlace rápido. Imprimila o mandala por WhatsApp a quien la necesite.
- Pasales la dirección del enlace rápido, `http://127.0.0.1:8090`, a quienes solo piden cosas.

## Claves: qué es cada una

Ninguna se escribe a mano en un archivo: se cargan con `./clave.sh NOMBRE`, que no las muestra ni las deja en el
historial. `./revisar.sh` dice cuáles faltan, sin mostrarlas.

| Clave                        | Para qué                                          | De dónde sale                            | Paso | Archivo         |
| ---------------------------- | ------------------------------------------------- | ---------------------------------------- | ---- | --------------- |
| `POSTGRES_PASSWORD` y otras  | Internas de Plane                                 | Las crea `preparar.sh`. No se tocan      | 3    | `servidor/.env` |
| `ADMIN_PASSWORD`             | Entrar a `:8090/admin`                            | `./clave.sh ADMIN_PASSWORD --azar`       | 3    | `../.env`       |
| `PLANE_API_KEY`              | El servicio entra a Plane                         | Token de la cuenta del sistema           | 6    | `../.env`       |
| `PLANE_WEBHOOK_SECRET`       | Comprobar que los avisos vienen de Plane          | Lo muestra Plane al crear el webhook     | 8    | `../.env`       |
| `TELEGRAM_BOT_TOKEN`         | El bot de Telegram                                | @BotFather                               | 10   | `../.env`       |
| `TELEGRAM_CHAT_ID`           | El grupo general de Telegram                      | Lo contesta el bot en el grupo           | 10   | `../.env`       |
| `ANTHROPIC_API_KEY`          | IA que clasifica (opcional)                       | console.anthropic.com                    | 11   | `../.env`       |
| `OPENCODE_PASSWORD`          | Entre el servicio y la IA de «Pedir solución»     | La crea `preparar.sh` (o el paso 12)     | 12   | `servidor/.env` |
| `OPENCODE_ANTHROPIC_API_KEY` | El modelo pago de «Pedir solución» (opcional)     | console.anthropic.com                    | 12   | `servidor/.env` |
| `CHAT_WEBHOOK_URL`           | Avisos a Slack, Discord, Google Chat o Mattermost | La app de chat (ver [README](README.md)) | —    | `../.env`       |

**Cambiar una clave:** volvé a correr `./clave.sh NOMBRE` y después
`docker compose up -d --force-recreate tickets-bridge` (o `docker compose up -d` si estaba en `servidor/.env`).

**Si una clave se filtró:** creá una nueva donde salió (Plane, @BotFather con `/revoke`, Anthropic), cargala con
`./clave.sh` y borrá la vieja de su origen.

## Prender y apagar el sistema

Todos estos comandos se corren desde la carpeta de la instalación. Si abriste una terminal nueva, primero:

```bash
cd ~/tickets/integrations/tickets-bridge/servidor
```

**Se apagó la compu o se cortó la luz.** No hay que hacer nada: al prender, Docker arranca solo y levanta todo. Tarda
entre 2 y 5 minutos. Para confirmar que volvió:

```bash
./revisar.sh
```

Si algo dice `FALTA` o no arrancó solo, levantalo a mano:

```bash
docker compose up -d
```

Y esperá a que Plane esté listo (el mismo comando del paso 4):

```bash
until [ "$(curl -s -o /dev/null -w '%{http_code}' "http://$(grep '^APP_DOMAIN=' .env | cut -d= -f2)/api/instances/")" = 200 ]; do echo "arrancando..."; sleep 15; done; echo "Plane está listo"
```

**Quiero apagarlo un rato.** No borra datos; queda apagado hasta que lo prendas, aunque se reinicie la compu:

```bash
docker compose stop
```

**Prenderlo de nuevo después de apagarlo:**

```bash
docker compose up -d
```

**Reiniciar todo** (por ejemplo, si algo quedó trabado):

```bash
docker compose restart
```

> **Nunca uses `docker compose down -v`**: borra la base de datos y los archivos adjuntos.

## Ver cuánto consume

`htop` muestra en vivo cuánto procesador y memoria usa la computadora. La primera vez se instala:

```bash
sudo apt install -y htop
```

Y se abre con:

```bash
htop
```

Arriba, las barras numeradas son los núcleos del procesador y `Mem` es la memoria; abajo, la lista de programas. Con
F6 elegís por qué ordenar (por ejemplo `PERCENT_MEM`, la memoria) y con `q` salís. Lo normal en reposo es que las
barras estén bajas y que quede memoria libre.

Para ver lo que usa cada parte del sistema (Plane, la base de datos, el servicio de tickets), una sola vez:

```bash
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'
```

En reposo todo junto usa alrededor de 1,5 GB de memoria y casi nada de procesador; sube un rato al crear tickets o
cuando la IA busca una solución. Para guardar una foto y mandársela a alguien:

```bash
(date; free -h; docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}') > ~/consumo.txt
```

Queda en el archivo `consumo.txt`, en tu carpeta personal.

## Tareas de todos los días

Desde la misma carpeta (`cd ~/tickets/integrations/tickets-bridge/servidor`).

**Cambié `config.yaml` o se sumó una persona.** Hay que correr los dos, en este orden:

```bash
docker compose run --rm tickets-bridge python -m bridge.bootstrap
```

```bash
docker compose restart tickets-bridge
```

Las reglas, los equipos, las guías y las respuestas rápidas también se cambian desde `http://127.0.0.1:8090/admin`,
sin reiniciar nada.

**Hay cambios nuevos en el repo.** Primero la copia, después la actualización:

```bash
./backup.sh && git pull && docker compose build && docker compose up -d && ./revisar.sh
```

**Quiero ver si todo anda:**

```bash
./revisar.sh
```

## Si algo falla

| Qué pasa                                              | Qué revisar                                                                                             |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `permission denied` al usar `docker`                  | Cerrar la sesión de Linux y volver a entrar (paso 1.3)                                                  |
| `docker compose build` se corta                       | Falta memoria: cerrá otros programas y corrélo de nuevo; sigue desde donde quedó                        |
| Nadie puede entrar                                    | Que el servidor esté prendido y con la misma IP. Después, `./revisar.sh`                                |
| Entra por otra dirección y no puede iniciar sesión    | Usar siempre la dirección que se le pasó a `preparar.sh` (`grep APP_DOMAIN .env`)                       |
| No aparecen el fondo, las portadas o «Pedir solución» | Entrar con la IP y no con `localhost`; recargar con Ctrl + Shift + R                                    |
| Los tickets no se clasifican                          | `./revisar.sh`, los logs del paso 9 y que el webhook siga activo: Plane lo apaga si falla muchas veces  |
| `401 Unauthorized` en los logs                        | Que `PLANE_WEBHOOK_SECRET` sea el del webhook actual: `./clave.sh PLANE_WEBHOOK_SECRET`                 |
| El ticket queda sin asignar                           | El comentario del ticket dice el motivo. Suele ser `max_open`, `max_difficulty` o alguien que no aceptó |
| No llegan avisos de Telegram                          | `kind: telegram` en `config.yaml`, el token y que la persona haya tocado Iniciar en el bot              |

## Seguridad

Esto está pensado para usarse **solo dentro de la oficina**: la conexión es `http`, sin cifrar. No abras los puertos
80 ni 8090 del router hacia internet. Si alguien necesita entrar desde su casa, conviene una VPN.

## Cómo queda armado

- **Plane** usa las imágenes oficiales (v1.5.1). Solo la **web** se compila desde este repo, porque tiene nuestros
  agregados: la marca, el inicio con cuadros, los colores de equipo, el tutorial, la guía en PDF, las portadas y el
  fondo de pantalla.
- **tickets-bridge** habla con Plane por adentro. El puerto 8090 es para el enlace rápido, la administración y los avisos.
- **Está apagado lo que un sistema de tickets no usa**: los tableros públicos (`space`) y la edición de páginas en vivo
  (`live`). Para prenderlos, poné `SPACE_REPLICAS=1` o `LIVE_REPLICAS=1` en `servidor/.env` y corré `docker compose up -d`.

Los archivos de la instalación están en `integrations/tickets-bridge/servidor/`:

| Archivo              | Para qué sirve                                       |
| -------------------- | ---------------------------------------------------- |
| `docker-compose.yml` | Junta Plane, el servicio de tickets y la IA opcional |
| `plane-cambios.yml`  | Lo único que cambia del Plane oficial: nuestra web   |
| `preparar.sh`        | Crea la configuración con claves al azar             |
| `clave.sh`           | Carga una clave sin mostrarla                        |
| `revisar.sh`         | Revisa que todo esté completo y andando              |
| `backup.sh`          | Hace una copia de seguridad                          |
| `restaurar.sh`       | Vuelve a una copia                                   |

## En una compu de pruebas (desarrollo)

Para quien programa: el sistema corre por partes, sin compilar la web, y los cambios se ven al guardar. Se levanta en
tres partes, desde la carpeta del proyecto. Las dos primeras vuelven solas después de reiniciar la compu; la web no.

**1. Plane** (base de datos, API y procesos de fondo, en el puerto 8000):

```bash
docker compose -f docker-compose-local.yml up -d
```

**2. El servicio de tickets** (puerto 8090), con la IA de «Pedir solución»:

```bash
cd integrations/tickets-bridge && docker compose -f docker-compose.yml --profile ia up -d && cd ../..
```

**3. La web** (puerto 3003). Queda corriendo en esa terminal; se corta con Ctrl + C:

```bash
pnpm --filter web exec react-router dev --port 3003 --strictPort
```

La primera vez, antes del paso 3, hay que instalar las dependencias con `pnpm install`. Después se entra a
`http://localhost:3003`.

Para ver qué está prendido:

```bash
docker compose -f docker-compose-local.yml ps && docker compose -f integrations/tickets-bridge/docker-compose.yml ps
```
