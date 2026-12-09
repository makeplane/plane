#!/usr/bin/env bash
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# revisa que la instalación esté completa y andando. no cambia nada ni muestra ninguna clave.
# uso, desde esta carpeta: ./revisar.sh
set -uo pipefail
cd "$(dirname "$0")"

problemas=0
avisos=0
ok() { printf '  OK     %s\n' "$1"; }
mal() { printf '  FALTA  %s\n' "$1"; problemas=$((problemas + 1)); }
ojo() { printf '  AVISO  %s\n' "$1"; avisos=$((avisos + 1)); }

# el valor de una variable de un .env, sin mostrarlo
valor() { grep -E "^$2=" "$1" 2>/dev/null | tail -1 | cut -d= -f2-; }

echo "Archivos de configuración"
for archivo in .env ../.env ../config.yaml; do
  if [ -f "$archivo" ]; then ok "$archivo existe"; else mal "$archivo no existe: mirá el paso 3 de INSTALACION.md"; fi
done
if [ -f ../.env ] && [ "$(stat -c %a ../.env)" != "600" ]; then
  ojo "../.env lo pueden leer otros usuarios de la compu: chmod 600 ../.env"
fi

echo
echo "Claves"
for clave in PLANE_API_KEY PLANE_WEBHOOK_SECRET; do
  if [ -n "$(valor ../.env "$clave")" ]; then ok "$clave cargada"; else mal "$clave vacía en ../.env"; fi
done
for clave in ADMIN_PASSWORD TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID ANTHROPIC_API_KEY; do
  if [ -n "$(valor ../.env "$clave")" ]; then ok "$clave cargada"; else echo "  -      $clave vacía (es opcional)"; fi
done
if [ -n "$(valor .env OPENCODE_PASSWORD)" ]; then ok "OPENCODE_PASSWORD cargada"; else ojo "OPENCODE_PASSWORD vacía: el botón «Pedir solución» no va a aparecer"; fi

echo
echo "config.yaml"
if grep -qE '(dev|atc|mkt)[0-9]@tiendanegocio\.com' ../config.yaml 2>/dev/null; then
  ojo "todavía tiene los emails de ejemplo (dev1@, atc1@...): cambialos por los de verdad (paso 7)"
else
  ok "sin emails de ejemplo"
fi
if [ -n "$(valor ../.env TELEGRAM_BOT_TOKEN)" ] && ! grep -qE '^  kind: telegram' ../config.yaml 2>/dev/null; then
  ojo "hay token de Telegram pero notifications.kind no es telegram (paso 10)"
fi

echo
echo "Contenedores"
if ! docker compose version >/dev/null 2>&1; then
  mal "docker compose no responde: mirá el paso 1"
else
  estados="$(docker compose ps --all --format '{{.Service}} {{.State}}' 2>/dev/null)"
  if [ -z "$estados" ]; then
    mal "no hay nada levantado: docker compose up -d"
  else
    while read -r servicio estado; do
      case "$servicio" in migrator) continue ;; esac
      if [ "$estado" = "running" ]; then ok "$servicio"; else mal "$servicio está $estado: docker compose logs --tail 50 $servicio"; fi
    done <<<"$estados"
  fi
fi

echo
echo "Desde la red"
dominio="$(valor .env APP_DOMAIN)"
if [ -z "$dominio" ]; then
  mal "APP_DOMAIN vacío en .env"
else
  codigo="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "http://$dominio/api/instances/")"
  if [ "$codigo" = "200" ]; then ok "Plane responde en http://$dominio"; else mal "Plane no responde en http://$dominio (dio $codigo; 502 es que todavía arranca)"; fi
  codigo="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "http://$dominio:8090/health")"
  if [ "$codigo" = "200" ]; then ok "tickets-bridge responde en http://$dominio:8090"; else mal "tickets-bridge no responde en el puerto 8090 (dio $codigo)"; fi

  token="$(valor ../.env PLANE_API_KEY)"
  slug="$(grep -E '^workspace_slug:' ../config.yaml 2>/dev/null | awk '{print $2}')"
  if [ -n "$token" ] && [ -n "$slug" ]; then
    codigo="$(curl -s -o /dev/null -m 10 -w '%{http_code}' -H "X-API-Key: $token" "http://$dominio/api/v1/workspaces/$slug/projects/")"
    case "$codigo" in
      200) ok "el token entra al workspace $slug" ;;
      401) mal "Plane rechaza PLANE_API_KEY: creá otro token (paso 6)" ;;
      403 | 404) mal "el token no ve el workspace $slug: revisá workspace_slug y que la cuenta sea administradora" ;;
      *) mal "no se pudo probar el token (dio $codigo)" ;;
    esac
  fi
  unset token
fi

echo
if [ "$problemas" -eq 0 ]; then
  echo "Todo en orden$([ "$avisos" -gt 0 ] && echo ", con $avisos aviso(s) para mirar")."
else
  echo "Hay $problemas cosa(s) para arreglar$([ "$avisos" -gt 0 ] && echo " y $avisos aviso(s)")."
  exit 1
fi
