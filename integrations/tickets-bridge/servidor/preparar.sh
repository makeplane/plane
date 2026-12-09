#!/usr/bin/env bash
# crea el .env del servidor con claves al azar. uso: ./preparar.sh 192.168.1.50
# apaga space (tableros públicos) y live (edición de páginas en vivo): para volver a
# prenderlos, poné SPACE_REPLICAS=1 o LIVE_REPLICAS=1 en el .env.
set -euo pipefail
cd "$(dirname "$0")"

dominio="${1:?falta la ip o el nombre del servidor, ejemplo: ./preparar.sh 192.168.1.50}"
if [ -e .env ]; then
  echo "ya existe .env y no lo toco: sus claves son las que usa la base de datos" >&2
  exit 1
fi

clave() { openssl rand -hex 24; }

umask 077
sed \
  -e "s|^APP_DOMAIN=.*|APP_DOMAIN=$dominio|" \
  -e "s|^APP_RELEASE=.*|APP_RELEASE=v1.5.1|" \
  -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(clave)|" \
  -e "s|^RABBITMQ_PASSWORD=.*|RABBITMQ_PASSWORD=$(clave)|" \
  -e "s|^SECRET_KEY=.*|SECRET_KEY=$(clave)|" \
  -e "s|^LIVE_SERVER_SECRET_KEY=.*|LIVE_SERVER_SECRET_KEY=$(clave)|" \
  -e "s|^AWS_ACCESS_KEY_ID=.*|AWS_ACCESS_KEY_ID=$(clave)|" \
  -e "s|^AWS_SECRET_ACCESS_KEY=.*|AWS_SECRET_ACCESS_KEY=$(clave)|" \
  -e "s|^SPACE_REPLICAS=.*|SPACE_REPLICAS=0|" \
  -e "s|^LIVE_REPLICAS=.*|LIVE_REPLICAS=0|" \
  -e "s|^GUNICORN_WORKERS=.*|GUNICORN_WORKERS=2|" \
  -e "s|^API_KEY_RATE_LIMIT=.*|API_KEY_RATE_LIMIT=300/minute|" \
  -e "s|^WEBHOOK_ALLOWED_HOSTS=.*|WEBHOOK_ALLOWED_HOSTS=tickets-bridge.interno|" \
  ../../../deployments/cli/community/variables.env > .env
# la clave entre el tickets-bridge y opencode (botón "pedir solución")
echo "OPENCODE_PASSWORD=$(clave)" >> .env
echo "listo: se creó $(pwd)/.env"
