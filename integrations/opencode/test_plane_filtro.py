# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""el filtro entre opencode y el servidor mcp de plane, en lectura y en escritura.

python3 -m pytest integrations/opencode
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import plane_filtro as filtro

AQUI = Path(__file__).resolve().parent


def llamada(name: str, **arguments) -> str:
    return json.dumps(
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    )


def test_las_lecturas_pasan():
    assert filtro.filtrar(llamada("workitem", action="retrieve_by_identifier", workitem_identifier="TCK-1")) is None
    assert filtro.filtrar(llamada("workitem", action="search", query="checkout")) is None
    assert filtro.filtrar(llamada("workitem_activity", project_id="p", work_item_id="w")) is None


def test_lo_que_no_es_una_llamada_a_una_herramienta_pasa():
    assert filtro.filtrar(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})) is None
    assert filtro.filtrar("esto no es json") is None


def test_las_escrituras_se_bloquean():
    for name, action in [
        ("workitem_comment", "create"),
        ("workitem", "update"),
        ("label", "delete"),
        ("project", "archive"),
    ]:
        respuesta = filtro.filtrar(llamada(name, action=action))
        assert respuesta is not None and respuesta["id"] == 7
        assert respuesta["result"]["isError"] is True
        assert action in respuesta["result"]["content"][0]["text"]


def test_sin_accion_o_con_argumentos_raros_se_bloquea():
    assert filtro.filtrar(llamada("workitem")) is not None
    sin_argumentos = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "workitem", "arguments": "x"},
    }
    assert filtro.filtrar(json.dumps(sin_argumentos)) is not None


def test_la_clave_se_lee_del_archivo_de_al_lado(tmp_path, monkeypatch):
    (tmp_path / "plane-token").write_text("plane_api_prueba\n", encoding="utf-8")
    monkeypatch.delenv("PLANE_API_KEY", raising=False)
    monkeypatch.setattr(filtro, "__file__", str(tmp_path / "plane_filtro.py"))
    assert filtro.entorno()["PLANE_API_KEY"] == "plane_api_prueba"
    # si ya viene en el entorno, manda esa
    monkeypatch.setenv("PLANE_API_KEY", "plane_api_otra")
    assert filtro.entorno()["PLANE_API_KEY"] == "plane_api_otra"


def test_de_punta_a_punta_con_un_servidor_falso(tmp_path):
    # un servidor mcp que contesta "llegó" a todo lo que recibe
    falso = tmp_path / "servidor.py"
    falso.write_text(
        textwrap.dedent(
            """
            import json, sys
            for linea in sys.stdin:
                mensaje = json.loads(linea)
                print(json.dumps({"jsonrpc": "2.0", "id": mensaje["id"], "result": "llegó"}), flush=True)
            """
        ),
        encoding="utf-8",
    )
    entrada = "\n".join([llamada("workitem", action="list"), llamada("workitem", action="delete")]) + "\n"
    salida = subprocess.run(
        [sys.executable, str(AQUI / "plane_filtro.py"), sys.executable, str(falso)],
        input=entrada,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    ).stdout.splitlines()
    # la lectura llegó al servidor; el borrado lo contestó el filtro y el servidor nunca lo vio
    respuestas = [json.loads(linea)["result"] for linea in salida]
    assert len(respuestas) == 2 and "llegó" in respuestas
    (bloqueo,) = [r for r in respuestas if r != "llegó"]
    assert bloqueo["isError"] is True and "delete" in bloqueo["content"][0]["text"]


def test_en_escritura_se_trabaja_con_los_tickets():
    for name, action in [
        ("workitem", "create"),
        ("workitem", "update"),
        ("workitem", "manage_assignee"),
        ("workitem_comment", "create"),
        ("workitem_relation", "create"),
    ]:
        assert filtro.filtrar(llamada(name, action=action), "escritura") is None, (name, action)
        # en lectura, lo mismo se bloquea
        assert filtro.filtrar(llamada(name, action=action), "lectura") is not None


def test_en_escritura_no_se_borra_ni_se_toca_la_configuracion():
    for name, action in [
        ("workitem", "delete"),
        ("workitem", "archive"),
        ("workitem_comment", "delete"),
        ("project", "update"),
        ("state", "create"),
        ("label", "create"),
        ("member", "update"),
        ("workitem", "una_accion_nueva"),
    ]:
        respuesta = filtro.filtrar(llamada(name, action=action), "escritura")
        assert respuesta is not None, (name, action)
        assert "no borrar" in respuesta["result"]["content"][0]["text"]


def test_el_modo_sale_del_entorno(monkeypatch):
    monkeypatch.setenv("PLANE_MODO", "Escritura")
    assert filtro.modo() == "escritura"
    # cualquier otra cosa es lectura
    for raro in ("", "todo", "admin"):
        monkeypatch.setenv("PLANE_MODO", raro)
        assert filtro.modo() == "lectura"
    monkeypatch.delenv("PLANE_MODO")
    assert filtro.modo() == "lectura"
