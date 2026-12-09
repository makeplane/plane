# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""las portadas de las tarjetas: quién las cambia y qué se acepta."""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bridge import covers
from bridge.config import Settings

from . import test_telegram
from .test_telegram import dev

office = test_telegram.office
PLANE_PAGE = "http://plane.local:3003"
UUID = "0b5e8c1a-2f3d-4e5f-8a9b-0c1d2e3f4a5b"


@pytest.fixture
def web(office) -> TestClient:
    sessions = {"sesion-de-beto": dev(office, 2)}

    def plane_session(request: httpx.Request) -> httpx.Response:
        person = sessions.get(request.headers.get("cookie", "").removeprefix("session-id="))
        return httpx.Response(200, json={"id": person}) if person else httpx.Response(401)

    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k")
    app = FastAPI()
    app.include_router(covers.router(lambda: office.service, settings, httpx.MockTransport(plane_session)))
    client = TestClient(app)
    client.cookies.set("session-id", "sesion-de-beto")
    return client


def put(web: TestClient, item_id: str, kind: str, value: str = "", origin: str = PLANE_PAGE) -> httpx.Response:
    return web.post(f"/portadas/{item_id}", json={"kind": kind, "value": value}, headers={"Origin": origin})


def image_of(office, item_id: str) -> str:
    return f"/api/assets/v2/workspaces/tienda/projects/{UUID}/issues/{item_id}/attachments/{UUID}/"


def test_set_change_and_remove_a_cover(office, web):
    item = office.ticket("Banner de la promo")
    assert put(web, item["id"], "color", "#ff7a00").status_code == 200
    assert web.get("/portadas").json() == {"covers": {item["id"]: {"kind": "color", "value": "#ff7a00"}}}

    assert put(web, item["id"], "gradient", "atardecer").status_code == 200
    assert put(web, item["id"], "image", image_of(office, item["id"])).status_code == 200
    assert web.get("/portadas").json()["covers"][item["id"]]["kind"] == "image"

    assert put(web, item["id"], "none").status_code == 200
    assert web.get("/portadas").json() == {"covers": {}}


def test_only_colors_gradients_and_images_of_that_ticket(office, web):
    item, other = office.ticket("Banner"), office.ticket("Otro")
    for kind, value in [
        ("color", "red"),
        ("color", "#ff7a00;background:url(x)"),
        ("gradient", "<script>"),
        ("image", "https://otro.sitio/foto.png"),
        # una imagen de otro ticket
        ("image", image_of(office, other["id"])),
        ("video", "x"),
    ]:
        assert put(web, item["id"], kind, value).status_code == 400, (kind, value)
    assert web.get("/portadas").json() == {"covers": {}}


def test_only_people_of_the_project_from_the_plane_page(office, web):
    item = office.ticket("Banner")
    assert put(web, item["id"], "color", "#ff7a00", origin="https://otro.sitio").status_code == 401
    web.cookies.set("session-id", "sesion-vencida")
    response = put(web, item["id"], "color", "#ff7a00")
    assert response.status_code == 401
    # el mensaje se puede leer desde plane
    assert response.headers["access-control-allow-origin"] == PLANE_PAGE
    assert web.get("/portadas").json() == {"covers": {}}


def test_a_ticket_that_does_not_exist(office, web):
    assert put(web, "no-existe", "color", "#ff7a00").status_code == 404


def test_the_browser_can_ask_before_sending(office, web):
    response = web.options("/portadas/algo", headers={"Origin": PLANE_PAGE})
    assert response.headers["access-control-allow-origin"] == PLANE_PAGE
    assert "POST" in response.headers["access-control-allow-methods"]
    assert response.headers["access-control-allow-credentials"] == "true"
