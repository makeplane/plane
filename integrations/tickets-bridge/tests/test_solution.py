# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""el botón "pedir solución": quién puede tocarlo, qué se le manda a opencode y qué queda en el ticket."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bridge import solution
from bridge.config import Settings, Solution

from . import test_telegram
from .test_telegram import dev

office = test_telegram.office
PLANE_PAGE = "http://plane.local:3003"


class FakeOpenCode:
    """el servidor de opencode: contesta lo que diga ``answer`` y anota lo que le piden."""

    def __init__(self):
        self.sessions: list[dict] = []
        self.prompts: list[str] = []
        self.deleted: list[str] = []
        self.answer = "El error está en `carrito.py`:\n- falta sumar el envío\n- después probalo"
        self.outcome = "succeeded"
        self.slow = False
        # cuántas esperas siguen trabajando antes de terminar, y qué búsquedas va haciendo mientras
        self.busy_rounds = 0
        self.tools: list[dict] = []
        self.interrupted = 0
        self.down = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("no hay nadie", request=request)
        assert request.headers["authorization"].startswith("Basic ")
        path, method = request.url.path, request.method
        if path == "/api/session":
            self.sessions.append(json.loads(request.content))
            return httpx.Response(200, json={"data": {"id": "ses_1"}})
        if path.endswith("/prompt"):
            self.prompts.append(json.loads(request.content)["text"])
            return httpx.Response(200, json={"data": {}})
        if path.endswith("/wait"):
            if self.slow or self.busy_rounds > 0:
                self.busy_rounds -= 1
                self.tools.append({"type": "tool", "name": "read", "state": {"input": {"path": "/codigo/carrito.py"}}})
                raise httpx.ReadTimeout("tardó", request=request)
            return httpx.Response(204)
        if path.endswith("/interrupt"):
            self.interrupted += 1
            return httpx.Response(204)
        if path.endswith("/message"):
            messages = [
                {"type": "user", "time": {"created": 1}, "text": self.prompts[-1]},
                {"type": "assistant", "time": {"created": 1.5}, "content": list(self.tools)},
                {"type": "assistant", "time": {"created": 2}, "content": [{"type": "text", "text": "Miro..."}]},
                {"type": "assistant", "time": {"created": 3}, "content": [{"type": "text", "text": self.answer}]},
                {"type": "idle", "time": {"created": 4}, "outcome": self.outcome},
            ]
            return httpx.Response(200, json={"data": list(reversed(messages))})
        if method == "DELETE":
            self.deleted.append(path.rsplit("/", 1)[-1])
            return httpx.Response(204)
        raise AssertionError(f"no esperaba {method} {path}")


@pytest.fixture
def opencode() -> FakeOpenCode:
    return FakeOpenCode()


@pytest.fixture
def settings() -> Settings:
    return Settings(plane_base_url="http://plane.local", plane_api_key="k", opencode_password="clave-oc")


@pytest.fixture
def web(office, opencode, settings) -> TestClient:
    office.config.solution = Solution(per_day=3)
    sessions = {"sesion-de-beto": dev(office, 2), "sesion-de-afuera": "alguien-que-no-esta"}

    def plane_session(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/users/me/"
        person = sessions.get(request.headers.get("cookie", "").removeprefix("session-id="))
        return httpx.Response(200, json={"id": person}) if person else httpx.Response(401)

    # un reloj que avanza medio minuto cada vez que se lo mira: así lo que tarda no se espera de verdad
    now = iter(range(0, 100_000, 30))
    solver = solution.Solver(
        lambda: office.service,
        settings,
        solution.OpenCode(
            "http://opencode:4096", "clave-oc", httpx.MockTransport(opencode.handle), clock=lambda: next(now)
        ),
        plane_transport=httpx.MockTransport(plane_session),
    )
    app = FastAPI()
    app.include_router(solution.router(lambda: office.service, settings, solver))
    return TestClient(app)


def ask(web: TestClient, item: dict, session: str = "sesion-de-beto", origin: str = PLANE_PAGE) -> httpx.Response:
    web.cookies.set("session-id", session)
    return web.post(f"/solucion/{item['id']}", headers={"Origin": origin} if origin else {})


def test_the_answer_is_left_as_a_comment(office, web, opencode):
    item = office.ticket("No anda el checkout", description_html="<p>Al pagar no suma el envío</p>")
    office.plane.comments.append({"item": item["id"], "comment_html": "<p>Pasa solo con tarjeta</p>"})
    own = [c for c in office.plane.comments if c["item"] == item["id"] and c.get("external_source") == "tickets-bridge"]
    assert own, "el sistema ya comentó al clasificarlo"

    response = ask(web, item)
    assert response.status_code == 202
    assert response.headers["access-control-allow-origin"] == PLANE_PAGE
    assert response.headers["access-control-allow-credentials"] == "true"

    # el pedido lleva el ticket y sus comentarios, sin los del propio sistema
    (prompt,) = opencode.prompts
    assert "TCK-" in prompt and "Al pagar no suma el envío" in prompt and "Pasa solo con tarjeta" in prompt
    assert all(solution._plain(c["comment_html"])[:40] not in prompt for c in own)
    comment = office.comments(item)[-1]
    assert "Solución sugerida" in comment and "la pidió" in comment
    assert "<code>carrito.py</code>" in comment and "<li>falta sumar el envío</li>" in comment
    assert "Miro..." not in comment
    assert web.get(f"/solucion/{item['id']}").json()["state"] == "done"
    # la sesión de opencode se borra al terminar
    assert opencode.deleted == ["ses_1"]


def test_opencode_can_only_read(office, web, opencode):
    item = office.ticket("No anda el checkout")
    ask(web, item)
    rules = opencode.sessions[0]["permissions"]
    assert rules[0] == {"action": "*", "resource": "*", "effect": "deny"}
    allowed = {rule["action"] for rule in rules if rule["effect"] == "allow"}
    assert allowed == {"read", "grep", "glob", "list"}
    # las claves quedan bloqueadas después de permitir leer, así ganan ellas
    assert rules[-1]["effect"] == "deny" and opencode.sessions[0]["location"] == {"directory": "/codigo"}
    assert opencode.sessions[0]["model"] == {"providerID": "opencode", "id": "deepseek-v4.1-flash-free"}


def test_only_people_of_the_project_from_the_plane_page(office, web, opencode):
    item = office.ticket("No anda el checkout")
    assert ask(web, item, origin="https://otro.sitio").status_code == 403
    assert ask(web, item, origin="").status_code == 403
    assert ask(web, item, session="sesion-vencida").status_code == 401
    assert ask(web, item, session="sesion-de-afuera").status_code == 401
    assert opencode.prompts == []


def test_there_is_a_limit_per_day(office, web, opencode):
    items = [office.ticket(f"Pedido {n}") for n in range(4)]
    assert [ask(web, item).status_code for item in items] == [202, 202, 202, 429]
    assert "3 pedidos de hoy" in ask(web, items[3]).json()["message"]
    office.clock = office.clock.replace(day=office.clock.day + 1)
    assert ask(web, items[3]).status_code == 202


def test_off_without_the_block_or_the_password(office, web, settings):
    assert web.get("/solucion").json() == {"enabled": True}
    settings.opencode_password = ""
    assert web.get("/solucion").json() == {"enabled": False}
    settings.opencode_password = "clave-oc"
    office.config.solution = None
    assert web.get("/solucion").json() == {"enabled": False}
    assert ask(web, office.ticket("Algo")).status_code == 404


def test_errors_are_shown_and_nothing_is_commented(office, web, opencode):
    item = office.ticket("No anda el checkout")
    before = len(office.comments(item))
    opencode.slow = True
    ask(web, item)
    status = web.get(f"/solucion/{item['id']}").json()
    assert status["state"] == "error" and "10 minutos" in status["message"]

    opencode.slow, opencode.outcome = False, "failed"
    ask(web, item)
    assert web.get(f"/solucion/{item['id']}").json()["state"] == "error"
    assert len(office.comments(item)) == before
    assert opencode.deleted == ["ses_1", "ses_1"]


def test_markdown_becomes_simple_html():
    text = "## Dónde está\nEn **bridge/app.py**.\n\n1. Cambiar `x`\n2. Probar\n```\nprint(1 < 2)\n```"
    assert solution.answer_html(text) == (
        "<p><strong>Dónde está</strong></p><p>En <strong>bridge/app.py</strong>.</p>"
        "<ul><li>Cambiar <code>x</code></li><li>Probar</li></ul><pre><code>print(1 &lt; 2)</code></pre>"
    )


def test_the_model_needs_a_provider():
    with pytest.raises(ValueError):
        Solution(model="deepseek")


def test_while_it_works_it_says_what_it_is_doing(office, web, opencode):
    item = office.ticket("No anda el checkout")
    seen: list[tuple[int, str]] = []
    opencode.busy_rounds = 2
    solver_ask = solution.OpenCode(
        "http://opencode:4096", "clave-oc", httpx.MockTransport(opencode.handle), clock=lambda: 0
    ).ask
    solver_ask("pedido", Solution(), "TCK-1", lambda steps, doing: seen.append((steps, doing)))
    assert [steps for steps, _ in seen] == [1, 2]
    status = web.get(f"/solucion/{item['id']}").json()
    assert status == {"state": "idle", "message": "", "steps": 0, "doing": "", "seconds": 0}


def test_progress_in_words():
    messages = [
        {"type": "user", "time": {"created": 1}},
        {
            "type": "assistant",
            "time": {"created": 2},
            "content": [
                {"type": "reasoning"},
                {"type": "tool", "name": "grep", "state": {"input": {"pattern": "checkout"}}},
                {"type": "tool", "name": "glob", "state": {"input": {"pattern": "**/*.py"}}},
            ],
        },
    ]
    assert solution.progress_of(messages, "/codigo") == (2, "Mirando qué archivos hay")
    messages[1]["content"].pop()
    assert solution.progress_of(messages, "/codigo") == (1, "Buscando «checkout» en el código")
    messages.append({"type": "assistant", "time": {"created": 3}, "content": [{"type": "text", "text": "Listo"}]})
    assert solution.progress_of(messages, "/codigo") == (1, "Escribiendo la respuesta")
    assert solution.progress_of([], "/codigo") == (0, "Leyendo el ticket")


def test_after_many_steps_it_is_asked_to_answer(opencode):
    opencode.busy_rounds = 5
    oc = solution.OpenCode("http://opencode:4096", "clave-oc", httpx.MockTransport(opencode.handle), clock=lambda: 0)
    answer = oc.ask("pedido", Solution(max_steps=3), "TCK-1")
    assert opencode.interrupted == 1
    assert opencode.prompts == ["pedido", solution.ENOUGH]
    assert "carrito.py" in answer


def test_opencode_off_says_so(office, web, opencode):
    item = office.ticket("No anda el checkout")
    opencode.down = True
    ask(web, item)
    status = web.get(f"/solucion/{item['id']}").json()
    assert status["state"] == "error" and "OpenCode está apagado" in status["message"]
