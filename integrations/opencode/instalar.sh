#!/usr/bin/env bash
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# conecta opencode con los tickets de plane para la persona que lo corre, con su propio usuario.
# se puede correr las veces que haga falta: la segunda vez solo actualiza y mantiene el modo que había.
#
#   ./integrations/opencode/instalar.sh http://192.168.1.50              solo leer (el modo de siempre)
#   ./integrations/opencode/instalar.sh http://192.168.1.50 --escritura  también crear y cambiar tickets
#   ./integrations/opencode/instalar.sh --lectura                         volver a solo leer

set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESTINO="$HOME/.config/opencode"
CARPETA="$DESTINO/tickets"
VERSION_MCP="0.3.7"
ESPACIO="${PLANE_WORKSPACE_SLUG:-tienda-negocio}"

paso() { printf '\n\033[1m%s\033[0m\n' "$1"; }
falla() {
  printf '\n\033[31m%s\033[0m\n' "$1" >&2
  exit 1
}

paso "1. Revisando lo necesario"
command -v opencode >/dev/null || falla "Falta OpenCode. Instalalo con la guía de https://opencode.ai y volvé a correr esto."
command -v python3 >/dev/null || falla "Falta Python 3: sudo apt install python3"
command -v pipx >/dev/null || falla "Falta pipx: sudo apt install pipx && pipx ensurepath"
command -v curl >/dev/null || falla "Falta curl: sudo apt install curl"
echo "OpenCode, Python, pipx y curl están."

URL=""
MODO=""
for argumento in "$@"; do
  case "$argumento" in
    --escritura) MODO=escritura ;;
    --lectura) MODO=lectura ;;
    -*) falla "No conozco la opción $argumento. Las que hay: --escritura y --lectura." ;;
    *) URL="$argumento" ;;
  esac
done

# sin opción, queda el modo y la dirección que ya tenía
anterior() {
  python3 - "$DESTINO/opencode.json" "$1" <<'PY' 2>/dev/null || true
import json, sys
datos = json.load(open(sys.argv[1], encoding="utf-8"))
print(datos["mcp"]["servers"]["plane"]["environment"].get(sys.argv[2], ""))
PY
}
[ -n "$MODO" ] || MODO="$(anterior PLANE_MODO)"
[ "$MODO" = escritura ] || MODO=lectura
[ -n "$URL" ] || URL="$(anterior PLANE_BASE_URL)"

paso "2. Dirección de Plane"
if [ -z "$URL" ]; then
  read -r -p "Dirección de Plane (por ejemplo http://192.168.1.50): " URL
fi
URL="${URL%/}"
if [ "$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$URL/api/instances/")" != "200" ]; then
  falla "No se llega a Plane en $URL. Revisá la dirección y que estés en la red de la oficina."
fi
echo "Plane responde en $URL."

paso "3. Servidor MCP de Plane"
if pipx list --short 2>/dev/null | grep -q '^plane-mcp-server '; then
  echo "Ya estaba instalado."
else
  pipx install "plane-mcp-server==$VERSION_MCP"
fi
MCP="$(pipx environment --value PIPX_BIN_DIR)/plane-mcp-server"
[ -x "$MCP" ] || falla "No encuentro plane-mcp-server en $MCP."

paso "4. Filtro y reglas (modo $MODO)"
mkdir -p "$CARPETA"
chmod 700 "$CARPETA"
install -m 700 "$AQUI/plane_filtro.py" "$CARPETA/plane_filtro.py"
# el filtro se llamaba así antes de tener modo escritura
rm -f "$CARPETA/plane_solo_lectura.py"
python3 - "$DESTINO" "$CARPETA" "$MCP" "$URL" "$ESPACIO" "$AQUI/AGENTS.md" "$MODO" <<'PY'
import json, os, sys

destino, carpeta, mcp, url, espacio, reglas, modo = sys.argv[1:]

# el servidor "plane" en opencode.json, sin tocar los demás
config = os.path.join(destino, "opencode.json")
datos = {}
if os.path.exists(config):
    try:
        with open(config, encoding="utf-8") as f:
            datos = json.load(f)
    except ValueError:
        sys.exit(f"{config} tiene comentarios o un error y no lo puedo editar solo. Agregá a mano el servidor 'plane'.")
servidores = datos.setdefault("mcp", {}).setdefault("servers", {})
servidores["plane"] = {
    "type": "local",
    "command": ["python3", os.path.join(carpeta, "plane_filtro.py"), mcp, "stdio"],
    "environment": {"PLANE_WORKSPACE_SLUG": espacio, "PLANE_BASE_URL": url, "PLANE_MODO": modo},
}
with open(config, "w", encoding="utf-8") as f:
    json.dump(datos, f, indent=2, ensure_ascii=False)
    f.write("\n")

# las reglas van entre marcas, así se actualizan sin pisar lo que la persona tenga en su AGENTS.md
inicio, fin = "<!-- tickets-tienda-negocio:inicio -->", "<!-- tickets-tienda-negocio:fin -->"
# las reglas cambian según el modo: en escritura, primero se pregunta
if modo == "escritura":
    permiso = (
        "Modo actual: **escritura**. Podés crear y cambiar tickets, comentarios, links y relaciones (por ejemplo "
        "mover de estado, asignar o cambiar la prioridad). Antes de cada cambio decí exactamente qué vas a hacer y "
        "esperá que la persona te diga que sí. Borrar, archivar y cambiar la configuración de Plane está bloqueado."
    )
else:
    permiso = (
        "Modo actual: **solo lectura**. Podés listar, buscar y leer, pero no crear, cambiar ni borrar nada. Si algo "
        "hay que cambiar en Plane, decí qué harías y la persona lo hace."
    )
with open(reglas, encoding="utf-8") as f:
    bloque = f"{inicio}\n{f.read().strip()}\n\n{permiso}\n{fin}"
agents = os.path.join(destino, "AGENTS.md")
actual = open(agents, encoding="utf-8").read() if os.path.exists(agents) else ""
if inicio in actual and fin in actual:
    antes, resto = actual.split(inicio, 1)
    nuevo = antes + bloque + resto.split(fin, 1)[1]
else:
    nuevo = (actual.rstrip() + "\n\n" if actual.strip() else "") + bloque + "\n"
with open(agents, "w", encoding="utf-8") as f:
    f.write(nuevo)
print("opencode.json y AGENTS.md listos.")
PY

paso "5. Tu token de Plane"
TOKEN_ARCHIVO="$CARPETA/plane-token"
valido() {
  # el encabezado sale de un archivo temporal del shell, así el token no aparece en la lista de procesos
  [ "$(curl -s -o /dev/null -m 10 -w '%{http_code}' -H @<(printf 'X-API-Key: %s\n' "$(cat "$TOKEN_ARCHIVO")") "$URL/api/v1/users/me/")" = "200" ]
}
if [ -s "$TOKEN_ARCHIVO" ] && valido; then
  echo "Ya tenías un token que funciona."
else
  echo "En Plane, abrí la configuración de tu perfil: Desarrollador > Tokens de acceso personal > Agregar token de acceso."
  echo "Ponele de nombre 'opencode', crealo y copiá el token (Plane lo muestra una sola vez)."
  for intento in 1 2 3; do
    read -r -p "Pegá el token acá (Ctrl+Shift+V) y apretá Enter: " TOKEN
    TOKEN="$(printf '%s' "$TOKEN" | tr -d '[:space:]')"
    (umask 077 && printf '%s' "$TOKEN" >"$TOKEN_ARCHIVO")
    unset TOKEN
    # borra de la pantalla la línea con el token
    printf '\033[1A\033[2K'
    if valido; then
      echo "Token guardado y probado."
      break
    fi
    echo "Plane no aceptó ese token. Fijate que esté completo (empieza con plane_api_)."
    if [ "$intento" = 3 ]; then
      rm -f "$TOKEN_ARCHIVO"
      falla "No se pudo guardar el token. Volvé a correr esto cuando lo tengas."
    fi
  done
fi

paso "6. Avisándole a OpenCode"
opencode reload >/dev/null 2>&1 || true
conectado=no
# después de recargar tarda unos segundos en volver a conectarse
for _ in 1 2 3 4 5 6; do
  if opencode mcp list 2>/dev/null | grep -q 'plane .*connected'; then
    conectado=si
    break
  fi
  sleep 3
done
if [ "$conectado" = si ]; then
  if [ "$MODO" = escritura ]; then
    echo "Listo: OpenCode ya trabaja con los tickets de Plane. Puede crear y cambiar, pero no borrar ni archivar."
  else
    echo "Listo: OpenCode ya ve los tickets de Plane, en solo lectura."
  fi
else
  echo "Quedó instalado. Abrí OpenCode y corré 'opencode mcp list': 'plane' tiene que decir connected."
fi
echo
echo "Probalo: abrí 'opencode' y preguntale \"¿qué tickets urgentes hay abiertos en TCK?\""
