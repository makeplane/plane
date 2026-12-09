# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la pantalla para administrar reglas, equipos, guías y respuestas rápidas sin tocar config.yaml."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from bridge import admin, guidance
from bridge.app import create_app
from bridge.config import Settings

from . import test_telegram

office = test_telegram.office
PASSWORD = "clave-de-prueba"


@pytest.fixture
def web(office) -> TestClient:
    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k", admin_password=PASSWORD)
    client = TestClient(create_app(service=office.service, settings=settings))
    client.auth = ("admin", PASSWORD)
    return client


def test_it_asks_for_the_password(office, web):
    assert web.get("/admin", auth=("admin", "otra")).status_code == 401
    assert web.get("/admin/datos", auth=None).headers["www-authenticate"].startswith("Basic")
    page = web.get("/admin")
    assert page.status_code == 200 and "Administrar tickets" in page.text and "{{" not in page.text


def test_without_a_password_the_screen_does_not_exist(office):
    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k")
    client = TestClient(create_app(service=office.service, settings=settings))
    assert client.get("/admin", auth=("admin", "")).status_code == 404


def test_a_quick_reply_saved_here_shows_up_in_plane_right_away(office, web):
    replies = web.get("/admin/datos").json()["sections"]["quick_replies"]
    replies.append({"title": "Ya está", "text": "Quedó resuelto, avisame si vuelve a pasar."})
    data = web.put("/admin/datos/quick_replies", json=replies).json()
    assert data["changed"] == ["quick_replies"]
    assert "Ya está" in [r["title"] for r in web.get("/respuestas").json()["replies"]]


def test_a_new_guide_is_used_for_the_next_tickets(office, web):
    guide = {"title": "Wifi caído", "keywords": ["wifi"], "steps": ["Reiniciar el router"]}
    web.put("/admin/datos/guides", json=[guide])
    found = guidance.find_guide(office.service.config.guides, "No anda el wifi de la oficina")
    assert found is not None and found.title == "Wifi caído"


def test_a_wrong_rule_is_not_saved(office, web):
    rules_before = office.service.config.rules
    answer = web.put("/admin/datos/rules", json=[{"keywords": ["impresora"], "team": "no-existe"}])
    assert answer.status_code == 422 and "no-existe" in answer.json()["detail"]
    assert office.service.config.rules == rules_before
    assert office.service.store.get("admin:rules") is None


def test_teams_only_change_their_people(office, web):
    teams = web.get("/admin/datos").json()["sections"]["teams"]
    teams[0]["members"][0]["skills"] = ["redes"]
    teams[0]["members"][0]["max_open"] = 3
    assert web.put("/admin/datos/teams", json=teams).status_code == 200
    assert office.service.config.teams[0].members[0].skills == ["redes"]

    renamed = [{**teams[0], "name": "Otro nombre"}, *teams[1:]]
    assert web.put("/admin/datos/teams", json=renamed).status_code == 422
    stranger = [{**teams[0], "members": [{"email": "nadie@otro.com"}]}, *teams[1:]]
    answer = web.put("/admin/datos/teams", json=stranger)
    assert answer.status_code == 422 and "nadie@otro.com" in answer.json()["detail"]


def test_going_back_to_the_file_and_surviving_a_restart(office, web):
    web.put("/admin/datos/quick_replies", json=[{"title": "Hola", "text": "Hola, ya lo miro."}])
    # al reiniciar se arma de nuevo desde config.yaml y se aplica lo guardado
    office.service.config = office.service.file_config
    admin.load_saved(office.service)
    assert [r.title for r in office.service.config.quick_replies] == ["Hola"]

    data = web.delete("/admin/datos/quick_replies").json()
    assert data["changed"] == []
    assert office.service.config.quick_replies == office.service.file_config.quick_replies
