#!/usr/bin/env bash
# vuelve a una copia hecha con backup.sh. reemplaza todos los datos actuales.
# uso: ./restaurar.sh ~/backups-tickets/2026-12-10_030000
set -euo pipefail

copia="$(cd "${1:?falta la carpeta de la copia}" && pwd)"
cd "$(dirname "$0")"
for archivo in base.dump adjuntos.tar.gz; do
  [ -s "$copia/$archivo" ] || { echo "falta $archivo en $copia" >&2; exit 1; }
done

read -r -p "se reemplazan todos los datos actuales por los de $copia. escribí SI para seguir: " respuesta
[ "$respuesta" = "SI" ] || { echo "cancelado"; exit 1; }

docker compose stop proxy api worker beat-worker live tickets-bridge
docker compose up -d plane-db plane-minio
until docker compose exec -T plane-db sh -c 'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER"'; do sleep 1; done

docker compose exec -T plane-db sh -c \
  'export PGPASSWORD="$POSTGRES_PASSWORD"; dropdb -U "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T plane-db sh -c \
  'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' < "$copia/base.dump"

docker compose stop plane-minio
docker run --rm -i --volumes-from "$(docker compose ps -aq plane-minio)" postgres:15.7-alpine \
  sh -c 'find /export -mindepth 1 -delete && tar -C /export -xzf -' < "$copia/adjuntos.tar.gz"

# las copias hechas antes de que existiera la memoria no la tienen
if [ -s "$copia/bridge.db" ]; then
  docker compose run --rm -T --no-deps tickets-bridge sh -c 'cat > /data/bridge.db' < "$copia/bridge.db"
fi

docker compose up -d
echo "listo: se restauró $copia"
