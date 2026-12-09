#!/usr/bin/env bash
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# carga una clave en un .env sin abrir el archivo y sin que quede a la vista ni en el historial.
# uso, desde esta carpeta:
#   ./clave.sh PLANE_API_KEY            la pide (no se ve lo que pegás) y la guarda en ../.env
#   ./clave.sh ADMIN_PASSWORD --azar    inventa una al azar, la guarda y la muestra una vez para anotarla
#   ./clave.sh OPENCODE_ANTHROPIC_API_KEY --servidor   la guarda en servidor/.env en vez de ../.env
set -euo pipefail
cd "$(dirname "$0")"

nombre="${1:?falta el nombre, por ejemplo: ./clave.sh PLANE_API_KEY}"
shift
archivo=../.env
azar=false
for opcion in "$@"; do
  case "$opcion" in
    --servidor) archivo=.env ;;
    --azar) azar=true ;;
    *) echo "no conozco la opción $opcion" >&2; exit 1 ;;
  esac
done

if [[ ! "$nombre" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
  echo "el nombre va en mayúsculas, por ejemplo PLANE_API_KEY" >&2
  exit 1
fi
if [ ! -f "$archivo" ]; then
  echo "no existe $archivo: hacé antes el paso 3 de INSTALACION.md" >&2
  exit 1
fi

if $azar; then
  valor="$(openssl rand -base64 18 | tr -d '/+=')"
else
  read -rsp "Pegá $nombre y apretá Enter (no se ve lo que pegás): " valor
  echo
  # lo que se pega a veces trae espacios o un salto de línea al final
  valor="$(printf '%s' "$valor" | tr -d '[:space:]')"
fi
if [ -z "$valor" ]; then
  echo "no pegaste nada: no cambié $archivo" >&2
  exit 1
fi

# se reescribe el archivo sin la línea vieja y con la nueva al final, con los mismos permisos cerrados
umask 077
nuevo="$(mktemp "$archivo.XXXXXX")"
grep -v "^$nombre=" "$archivo" >"$nuevo" || true
printf '%s=%s\n' "$nombre" "$valor" >>"$nuevo"
chmod 600 "$nuevo"
mv "$nuevo" "$archivo"

if $azar; then
  echo "$nombre guardada en $archivo. Anotala en un lugar seguro, no se vuelve a mostrar: $valor"
else
  echo "$nombre guardada en $archivo."
fi
unset valor
