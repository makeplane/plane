# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""el fondo de cada persona: solo lo ve y lo cambia ella, y solo se aceptan colores, degradés y fotos."""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from bridge import backgrounds
from bridge.config import Settings

from . import test_telegram
from .test_telegram import dev

office = test_telegram.office
PLANE_PAGE = "http://plane.local:3003"
PHOTO = b"\xff\xd8\xff\xe0" + b"foto de la familia" * 10


@pytest.fixture
def web(office) -> TestClient:
    sessions = {"sesion-de-ana": dev(office, 1), "sesion-de-beto": dev(office, 2)}

    def plane_session(request: httpx.Request) -> httpx.Response:
        person = sessions.get(request.headers.get("cookie", "").removeprefix("session-id="))
        return httpx.Response(200, json={"id": person}) if person else httpx.Response(401)

    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k")
    app = FastAPI()
    app.include_router(backgrounds.router(lambda: office.service, settings, httpx.MockTransport(plane_session)))
    client = TestClient(app, headers={"Origin": PLANE_PAGE})
    client.cookies.set("session-id", "sesion-de-beto")
    return client


def as_person(web: TestClient, session: str) -> TestClient:
    web.cookies.set("session-id", session)
    return web


def test_each_person_has_their_own_background(web):
    assert web.get("/fondo").json() == {"background": None}
    assert web.post("/fondo", json={"kind": "color", "value": "#22c55e"}).status_code == 200
    assert web.get("/fondo").json() == {"background": {"kind": "color", "value": "#22c55e"}}
    # ana no ve el de beto
    assert as_person(web, "sesion-de-ana").get("/fondo").json() == {"background": None}

    as_person(web, "sesion-de-beto").post("/fondo", json={"kind": "gradient", "value": "aurora"})
    assert web.get("/fondo").json()["background"]["kind"] == "gradient"
    web.post("/fondo", json={"kind": "none"})
    assert web.get("/fondo").json() == {"background": None}


def test_a_photo_only_for_its_owner(web):
    response = web.post("/fondo/imagen", content=PHOTO, headers={"Content-Type": "image/jpeg"})
    assert response.status_code == 200 and response.json()["background"]["kind"] == "image"
    photo = web.get("/fondo/imagen")
    assert photo.content == PHOTO and photo.headers["content-type"] == "image/jpeg"
    assert photo.headers["cache-control"].startswith("private")
    assert photo.headers["access-control-allow-origin"] == PLANE_PAGE

    assert as_person(web, "sesion-de-ana").get("/fondo/imagen").status_code == 404
    assert as_person(web, "sesion-vencida").get("/fondo/imagen").status_code == 404
    # desde otra página, ni siquiera su dueño
    as_person(web, "sesion-de-beto")
    assert web.get("/fondo/imagen", headers={"Origin": "https://otro.sitio"}).status_code == 404


def test_only_colors_gradients_and_real_photos(web):
    for body in [{"kind": "color", "value": "red"}, {"kind": "gradient", "value": "<b>"}, {"kind": "image"}]:
        assert web.post("/fondo", json=body).status_code == 400, body
    assert (
        web.post("/fondo/imagen", content=b"<svg onload=x>", headers={"Content-Type": "image/png"}).status_code == 400
    )
    assert web.post("/fondo/imagen", content=PHOTO, headers={"Content-Type": "image/svg+xml"}).status_code == 400
    big = b"\xff\xd8\xff" + b"0" * backgrounds.MAX_IMAGE_BYTES
    assert web.post("/fondo/imagen", content=big, headers={"Content-Type": "image/jpeg"}).status_code == 413
    assert web.get("/fondo").json() == {"background": None}


def test_strangers_cannot_change_it(web):
    as_person(web, "sesion-vencida")
    assert web.post("/fondo", json={"kind": "color", "value": "#22c55e"}).status_code == 401
    assert web.post("/fondo/imagen", content=PHOTO, headers={"Content-Type": "image/jpeg"}).status_code == 401
    assert web.get("/fondo").status_code == 401
