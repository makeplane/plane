#!/bin/sh
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# arma la copia del código y levanta opencode. la copia sale de git, así que solo tiene lo que está subido:
# los .env y config.yaml con las claves no están. se rehace en cada arranque, con lo último del servidor.
set -eu

if [ -z "${OPENCODE_PASSWORD:-}" ]; then
  echo "falta OPENCODE_PASSWORD en servidor/.env" >&2
  exit 1
fi

find /codigo -mindepth 1 -delete
git -c safe.directory='*' --git-dir=/repo.git archive HEAD | tar -x -C /codigo
echo "copia del código lista: $(git -c safe.directory='*' --git-dir=/repo.git rev-parse --short HEAD)"

exec opencode serve --hostname 0.0.0.0 --port 4096
