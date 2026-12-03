#!/usr/bin/env bash
# guarda la base de datos, los archivos adjuntos, la memoria del tickets-bridge y la configuración.
# uso: ./backup.sh [carpeta]   (por defecto ~/backups-tickets)
set -euo pipefail
cd "$(dirname "$0")"

carpeta="${1:-$HOME/backups-tickets}"
dias=14
umask 077
mkdir -p "$carpeta"
destino="$carpeta/$(date +%Y-%m-%d_%H%M%S)"
# se arma con otro nombre para que una copia cortada a la mitad no parezca completa
temporal="$destino.incompleta"
mkdir "$temporal"

docker compose exec -T plane-db sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$temporal/base.dump"
docker run --rm --volumes-from "$(docker compose ps -q plane-minio)" postgres:15.7-alpine \
  tar -C /export -czf - . > "$temporal/adjuntos.tar.gz"
docker compose run --rm -T --no-deps tickets-bridge python -c '
import sqlite3, sys
copia = sqlite3.connect(":memory:")
sqlite3.connect("/data/bridge.db").backup(copia)
sys.stdout.buffer.write(copia.serialize())
' < /dev/null > "$temporal/bridge.db"
cp .env "$temporal/plane.env"
cp ../.env "$temporal/bridge.env"
cp ../config.yaml "$temporal/config.yaml"

mv "$temporal" "$destino"
find "$carpeta" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??_*' -mtime +"$dias" -exec rm -rf {} +
echo "copia guardada en $destino ($(du -sh "$destino" | cut -f1))"
