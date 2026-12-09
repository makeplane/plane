#!/usr/bin/env bash
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# pasa la guía a pdf con un navegador basado en chromium y la deja donde la abre ayuda > documentación.
# uso: ./docs/guia-de-uso/generar.sh
set -euo pipefail

aca="$(cd "$(dirname "$0")" && pwd)"
destino="$aca/../../apps/web/public/guia-de-uso.pdf"

navegador=""
for candidato in google-chrome chromium chromium-browser brave-browser; do
  if command -v "$candidato" >/dev/null 2>&1; then
    navegador="$candidato"
    break
  fi
done
if [ -z "$navegador" ]; then
  echo "falta un navegador: instalá google-chrome o chromium" >&2
  exit 1
fi

# un perfil aparte, así no choca con el navegador que esté abierto
perfil="$(mktemp -d)"
trap 'rm -rf "$perfil"' EXIT

"$navegador" --headless=new --disable-gpu --no-sandbox --user-data-dir="$perfil" \
  --no-pdf-header-footer --print-to-pdf="$destino" "file://$aca/guia.html" 2>/dev/null

echo "listo: $(realpath "$destino")"
