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


def test_people_of_a_team_change_and_must_have_an_account(office, web):
    teams = web.get("/admin/datos").json()["sections"]["teams"]
    teams[0]["members"][0]["skills"] = ["redes"]
    teams[0]["members"][0]["max_open"] = 3
    assert web.put("/admin/datos/teams", json=teams).status_code == 200
    assert office.service.config.teams[0].members[0].skills == ["redes"]

    stranger = [{**teams[0], "members": [{"email": "nadie@otro.com"}]}, *teams[1:]]
    answer = web.put("/admin/datos/teams", json=stranger)
    assert answer.status_code == 422 and "nadie@otro.com" in answer.json()["detail"]


def plane_labels(office) -> dict[str, dict]:
    return {label["name"]: label for label in office.plane.labels[office.project_id]}


def test_renaming_a_team_renames_its_label_in_plane(office, web):
    teams = web.get("/admin/datos").json()["sections"]["teams"]
    old_label = teams[0]["label"]
    label_id = plane_labels(office)[old_label]["id"]
    teams[0] = {**teams[0], "name": "Sistemas", "color": "#0f766e"}
    assert web.put("/admin/datos/teams", json=teams).status_code == 200

    # es la misma etiqueta: los tickets que ya la tenían quedan en el equipo
    renamed = plane_labels(office)["Equipo: Sistemas"]
    assert renamed["id"] == label_id and renamed["color"] == "#0f766e" and old_label not in plane_labels(office)
    assert office.service.config.teams[0].label == "Equipo: Sistemas"
    assert office.service.context().label_ids["equipo: sistemas"] == label_id

    # volver a lo del archivo le devuelve el nombre de antes
    web.delete("/admin/datos/teams")
    assert plane_labels(office)[old_label]["id"] == label_id


def test_a_new_team_gets_its_label_and_can_be_used_by_rules(office, web):
    data = web.get("/admin/datos").json()
    email = data["sections"]["teams"][0]["members"][0]["email"]
    new = {"name": "Logística", "color": "#f97316", "members": [{"email": email, "skills": ["envíos"]}]}
    assert web.put("/admin/datos/teams", json=[*data["sections"]["teams"], new]).status_code == 200

    team = office.service.config.teams[-1]
    assert (team.key, team.label) == ("logistica", "Equipo: Logística")
    assert plane_labels(office)["Equipo: Logística"]["color"] == "#f97316"
    rule = {"keywords": ["camión"], "team": "logistica"}
    assert web.put("/admin/datos/rules", json=[rule]).status_code == 200
    assert office.service.config.rules[0].team == "logistica"


def test_a_team_in_use_cannot_be_deleted(office, web):
    teams = web.get("/admin/datos").json()["sections"]["teams"]
    default = office.service.config.default_team
    answer = web.put("/admin/datos/teams", json=[t for t in teams if t["key"] != default])
    assert answer.status_code == 422 and default in answer.json()["detail"]
    twins = [*teams, {"name": teams[0]["name"]}]
    assert web.put("/admin/datos/teams", json=twins).json()["detail"] == "Hay dos equipos con el mismo nombre."
    assert office.service.store.get("admin:teams") is None


def test_request_types_of_the_form(office, web):
    kinds = [{"name": "Acceso a un sistema", "questions": [{"label": "¿Qué sistema?", "required": True}]}]
    data = web.put("/admin/datos/request_types", json=kinds).json()
    assert data["changed"] == ["request_types"]
    assert data["sections"]["request_types"][0]["name"] == "Acceso a un sistema"
    assert office.service.config.form.request_types[0].questions[0].label == "¿Qué sistema?"

    twins = [kinds[0], {"name": "Otro", "questions": [{"label": "A"}, {"label": "A"}]}]
    assert web.put("/admin/datos/request_types", json=twins).status_code == 422


def test_going_back_to_the_file_and_surviving_a_restart(office, web):
    web.put("/admin/datos/quick_replies", json=[{"title": "Hola", "text": "Hola, ya lo miro."}])
    # al reiniciar se arma de nuevo desde config.yaml y se aplica lo guardado
    office.service.config = office.service.file_config
    admin.load_saved(office.service)
    assert [r.title for r in office.service.config.quick_replies] == ["Hola"]

    data = web.delete("/admin/datos/quick_replies").json()
    assert data["changed"] == []
    assert office.service.config.quick_replies == office.service.file_config.quick_replies
