#!/usr/bin/env python3
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""filtro entre opencode y el servidor mcp de plane: decide qué puede hacer la ia en plane.

se pone entre opencode y plane-mcp-server. lo que no está permitido le contesta un error y nunca llega a plane.
lo instala instalar.sh. hay dos modos, según PLANE_MODO:

- lectura (el de siempre): solo leer y buscar.
- escritura: además crear y cambiar tickets, comentarios, links y relaciones. borrar, archivar y tocar la
  configuración (proyectos, estados, etiquetas, personas) sigue bloqueado.

    PLANE_MODO=escritura python3 plane_filtro.py plane-mcp-server stdio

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
# en modo escritura, lo que se suma: solo el trabajo de todos los días con los tickets, nada que borre.
# es una lista de lo permitido, así lo que agregue plane-mcp-server en otra versión queda bloqueado
ESCRITURAS = {
    "workitem": {"create", "update", "manage_assignee", "manage_label"},
    "workitem_comment": {"create", "update"},
    "workitem_link": {"create", "update"},
    "workitem_relation": {"create"},
}
MODOS = ("lectura", "escritura")
ARCHIVO_CLAVE = "plane-token"


def modo() -> str:
    """el modo elegido al instalar. cualquier cosa rara cuenta como lectura."""
    elegido = os.environ.get("PLANE_MODO", "lectura").strip().lower()
    return elegido if elegido in MODOS else "lectura"


def permitida(params: dict[str, Any], modo_actual: str = "lectura") -> bool:
    nombre = params.get("name")
    if nombre in SIEMPRE_PERMITIDAS:
        return True
    argumentos = params.get("arguments")
    if not isinstance(argumentos, dict):
        return False
    accion = argumentos.get("action")
    if accion in LECTURAS:
        return True
    return modo_actual == "escritura" and accion in ESCRITURAS.get(str(nombre), set())


def rechazo(mensaje: dict[str, Any], modo_actual: str = "lectura") -> dict[str, Any]:
    params = mensaje.get("params") or {}
    argumentos = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    hecho = f"La acción '{argumentos.get('action', '?')}' de '{params.get('name')}'"
    if modo_actual == "escritura":
        texto = (
            f"Bloqueado: {hecho} no está permitida. Se pueden crear y cambiar tickets, comentarios, links y "
            "relaciones, pero no borrar, archivar ni cambiar la configuración de Plane. Decile a la persona qué "
            "harías y que lo haga ella."
        )
    else:
        texto = (
            f"Bloqueado: Plane está en solo lectura. {hecho} crea, cambia o borra datos. Decile a la persona qué "
            "harías y que lo haga ella."
        )
    content = [{"type": "text", "text": texto}]
    return {"jsonrpc": "2.0", "id": mensaje.get("id"), "result": {"content": content, "isError": True}}


def filtrar(linea: str, modo_actual: str = "lectura") -> dict[str, Any] | None:
    """la respuesta de rechazo si la línea no está permitida; None si se puede mandar a plane."""
    try:
        mensaje = json.loads(linea)
    except ValueError:
        return None
    if not isinstance(mensaje, dict) or mensaje.get("method") != "tools/call":
        return None
    params = mensaje.get("params")
    if isinstance(params, dict) and permitida(params, modo_actual):
        return None
    return rechazo(mensaje, modo_actual)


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

    modo_actual = modo()
    hilo = threading.Thread(target=respuestas, daemon=True)
    hilo.start()
    try:
        for linea in sys.stdin:
            bloqueo = filtrar(linea, modo_actual)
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
