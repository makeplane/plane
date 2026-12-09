#!/usr/bin/env python3
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""filtro de solo lectura para el servidor mcp de plane.

se pone entre opencode y plane-mcp-server: deja pasar todo, salvo las llamadas que crean, cambian o borran
algo en plane. a esas les contesta un error y nunca llegan a plane. lo instala instalar.sh.

    python3 plane_solo_lectura.py plane-mcp-server stdio

la clave de plane se lee de PLANE_API_KEY o, si no está, del archivo plane-token que está al lado de este.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from typing import Any

# lo único que se puede hacer con las herramientas que tienen "action"
LECTURAS = {
    "list",
    "list_archived",
    "retrieve",
    "retrieve_by_identifier",
    "search",
    "count",
    "read_description_image",
    "worklog_summary",
    "get_features",
}
# herramientas que solo leen y no tienen "action"
SIEMPRE_PERMITIDAS = {"get_pql_reference", "workitem_activity"}
ARCHIVO_CLAVE = "plane-token"


def permitida(params: dict[str, Any]) -> bool:
    if params.get("name") in SIEMPRE_PERMITIDAS:
        return True
    argumentos = params.get("arguments")
    return isinstance(argumentos, dict) and argumentos.get("action") in LECTURAS


def rechazo(mensaje: dict[str, Any]) -> dict[str, Any]:
    params = mensaje.get("params") or {}
    argumentos = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    texto = (
        f"Bloqueado: Plane está en solo lectura. La acción '{argumentos.get('action', '?')}' de "
        f"'{params.get('name')}' crea, cambia o borra datos. Decile a la persona qué harías y que lo haga ella."
    )
    content = [{"type": "text", "text": texto}]
    return {"jsonrpc": "2.0", "id": mensaje.get("id"), "result": {"content": content, "isError": True}}


def filtrar(linea: str) -> dict[str, Any] | None:
    """la respuesta de rechazo si la línea es una escritura; None si se puede mandar a plane."""
    try:
        mensaje = json.loads(linea)
    except ValueError:
        return None
    if not isinstance(mensaje, dict) or mensaje.get("method") != "tools/call":
        return None
    params = mensaje.get("params")
    return None if isinstance(params, dict) and permitida(params) else rechazo(mensaje)


def entorno() -> dict[str, str]:
    env = dict(os.environ)
    # la clave va en un archivo aparte, así no queda escrita en opencode.json
    archivo = os.path.join(os.path.dirname(os.path.abspath(__file__)), ARCHIVO_CLAVE)
    if not env.get("PLANE_API_KEY") and os.path.exists(archivo):
        with open(archivo, encoding="utf-8") as clave:
            env["PLANE_API_KEY"] = clave.read().strip()
    return env


def main() -> int:
    servidor = subprocess.Popen(
        sys.argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, env=entorno()
    )
    escribir = threading.Lock()

    def a_opencode(linea: str) -> None:
        with escribir:
            sys.stdout.write(linea)
            sys.stdout.flush()

    def respuestas() -> None:
        for linea in servidor.stdout:
            a_opencode(linea)

    hilo = threading.Thread(target=respuestas, daemon=True)
    hilo.start()
    try:
        for linea in sys.stdin:
            bloqueo = filtrar(linea)
            if bloqueo is not None:
                a_opencode(json.dumps(bloqueo, ensure_ascii=False) + "\n")
                continue
            servidor.stdin.write(linea)
            servidor.stdin.flush()
        servidor.stdin.close()
    except BrokenPipeError:
        pass  # plane-mcp-server se cerró; su error ya salió por stderr
    codigo = servidor.wait()
    # que salgan las últimas respuestas de plane antes de cerrar
    hilo.join(timeout=5)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
