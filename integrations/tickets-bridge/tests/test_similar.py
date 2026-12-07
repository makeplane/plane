# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""archivos en el formulario, y el "¿no es este?" antes de crear un pedido repetido."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from bridge.app import create_app
from bridge.config import Settings
from bridge.telegram import MAX_FILE

from . import test_telegram
from .test_telegram import BETO, dev, message, photo, press

# la oficina con telegram: dev1 y dev2 tienen chat
office, bot, chat, _calls = test_telegram.office, test_telegram.bot, test_telegram.chat, test_telegram._calls


@pytest.fixture
def web(office) -> TestClient:
    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k", webhook_secret="s")
    return TestClient(create_app(service=office.service, settings=settings))


def a_file(name: str, mime: str, content: bytes = b"contenido") -> dict:
    return {"name": name, "type": mime, "data": base64.b64encode(content).decode()}


def request(office, **extra) -> dict:
    return {"person": dev(office, 2), "title": "No anda el checkout", **extra}


# -- archivos en el formulario --------------------------------------------------------


def test_form_attaches_files_and_shows_the_photos(office, web):
    files = [a_file("captura.png", "image/png", b"png"), a_file("factura.pdf", "application/pdf", b"pdf")]
    answer = web.post("/pedidos", json=request(office, files=files)).json()
    assert answer["ref"] == "TCK-1" and answer["problems"] == []
    (item,) = office.plane.items[office.project_id]
    assert [(u["item"], u["name"], u["type"], u["size"]) for u in office.plane.uploads] == [
        (item["id"], "captura.png", "image/png", 3),
        (item["id"], "factura.pdf", "application/pdf", 3),
    ]
    assert all(u["external_source"] == "tickets-formulario" and u["confirmed"] for u in office.plane.uploads)
    # la foto se ve en la descripción y el pdf queda solo como adjunto
    photo_id = office.plane.uploads[0]["external_id"]
    assert f'<image-component src="{photo_id}"' in item["description_html"]
    assert item["description_html"].count("<image-component") == 1
    assert ", con archivos adjuntos</p>" in item["description_html"]


def test_files_plane_refuses_do_not_stop_the_request(office, web):
    files = [a_file("programa.exe", "application/x-msdownload"), a_file("sin-tipo", "")]
    answer = web.post("/pedidos", json=request(office, files=files)).json()
    assert answer["problems"] == ["programa.exe: Plane no acepta ese tipo de archivo"]
    assert office.plane.uploads[0]["type"] == "application/octet-stream"
    assert len(office.plane.items[office.project_id]) == 1


@pytest.mark.parametrize(
    "files",
    [
        [{"name": "roto.png", "type": "image/png", "data": "no es base64!"}],
        [a_file("vacio.png", "image/png", b"")],
        [a_file("pesado.png", "image/png", b"x" * (MAX_FILE + 1))],
        [a_file(f"foto-{number}.png", "image/png") for number in range(6)],
    ],
)
def test_form_rejects_bad_files(office, web, files):
    assert web.post("/pedidos", json=request(office, files=files)).status_code == 422
    assert office.plane.items[office.project_id] == [] and office.plane.uploads == []


# -- "¿no es este?" en el formulario --------------------------------------------------


def test_similar_open_tickets_are_offered(office, web):
    first = office.ticket("El checkout no funciona", assignees=[dev(office, 1)])
    office.ticket("Cambiar el banner de la home")
    found = web.post("/parecidos", json={"title": "No anda el checkout", "details": "da error al pagar"}).json()
    assert found == {
        "similar": [
            {
                "id": first["id"],
                "ref": "TCK-1",
                "name": "El checkout no funciona",
                "url": "http://plane.local/tienda/browse/TCK-1/",
            }
        ]
    }
    assert web.post("/parecidos", json={"title": "Pedir sillas nuevas"}).json() == {"similar": []}
    # los cerrados ya no sirven para sumarse
    office.move(first, "completed")
    assert web.post("/parecidos", json={"title": "No anda el checkout"}).json() == {"similar": []}


def test_without_duplicates_settings_nothing_is_offered(office, web):
    office.ticket("El checkout no funciona")
    office.config.duplicates = None
    assert web.post("/parecidos", json={"title": "No anda el checkout"}).json() == {"similar": []}


def test_joining_from_the_form(office, web):
    item = office.ticket("El checkout no funciona", assignees=[dev(office, 1)], created_by=dev(office, 3))
    files = [a_file("captura.png", "image/png")]
    answer = web.post(f"/pedidos/{item['id']}/sumarme", json=request(office, details="con tarjeta", files=files))
    assert answer.json() == {"ref": "TCK-1", "url": "http://plane.local/tienda/browse/TCK-1/", "problems": []}
    # no se creó otro: el pedido quedó como comentario, con la foto a la vista
    assert len(office.plane.items[office.project_id]) == 1
    joined = office.comments(item)[-1]
    assert "(desde el formulario):" in joined and "<p>Necesito lo mismo:</p><p>No anda el checkout</p>" in joined
    assert f'<image-component src="{office.plane.uploads[0]["external_id"]}"' in joined
    assert office.plane.uploads[0]["item"] == item["id"]
    # el responsable se entera
    assert "1" in office.notifier.chats[-1] and "Necesito lo mismo" in office.notifier.messages[-1]
    assert office.service.store.followers(item["id"]) == [dev(office, 2)]


def test_who_joined_hears_the_news(office, web):
    item = office.ticket("El checkout no funciona", assignees=[dev(office, 1)], created_by=dev(office, 3))
    web.post(f"/pedidos/{item['id']}/sumarme", json=request(office))
    test_telegram.comment(office, item, dev(office, 1), "<p>Ya lo estoy viendo</p>")
    assert "2" in office.notifier.chats[-1]
    # se resolvió: le avisa, pero la pregunta de si quedó bien es solo para quien lo pidió
    office.move(item, "completed")
    told = [(chats, text) for chats, text in zip(office.notifier.chats, office.notifier.messages) if chats == ["2"]]
    assert told[-1][1].startswith("✅ Resuelto: TCK-1") and "¿Quedó resuelto?" not in told[-1][1]
    assert office.service.store.feedback(item["id"]) is not None


def test_cannot_join_closed_or_unknown_tickets(office, web):
    item = office.ticket("El checkout no funciona")
    office.move(item, "completed")
    assert web.post(f"/pedidos/{item['id']}/sumarme", json=request(office)).status_code == 404
    assert web.post("/pedidos/otro/sumarme", json=request(office)).status_code == 404
    other = office.ticket("Se cae el checkout")
    assert web.post(f"/pedidos/{other['id']}/sumarme", json=request(office, person="nadie")).status_code == 422
    assert not any("Necesito" in comment for comment in office.comments(other))


# -- "¿no es este?" en telegram --------------------------------------------------------


def test_telegram_offers_the_similar_ones(office, bot, chat):
    item = office.ticket("El checkout no funciona", assignees=[dev(office, 1)])
    original = message(BETO, "No anda el checkout\nda error al pagar")
    bot.handle({"message": original})
    offer = chat.last("sendMessage")
    assert "👀 Puede que ya esté pedido:\n• TCK-1 El checkout no funciona (http://plane.local/" in offer["text"]
    rows = offer["reply_markup"]["inline_keyboard"]
    assert [row[0]["callback_data"] for row in rows] == [f"sumarme:{item['id']}", "crear", "cancelar"]

    assert press(bot, BETO, f"sumarme:{item['id']}", reply_to_message=original) == "Sumado a TCK-1"
    assert len(office.plane.items[office.project_id]) == 1
    joined = office.comments(item)[-1]
    assert "(desde Telegram):" in joined and "<p>da error al pagar</p>" in joined
    assert chat.last("editMessageText")["text"].startswith("🙋 Te sumé a TCK-1 (http://plane.local/")
    assert office.service.store.followers(item["id"]) == [dev(office, 2)]


def test_telegram_can_still_create_it(office, bot, chat):
    office.ticket("El checkout no funciona")
    original = message(BETO, "No anda el checkout")
    bot.handle({"message": original})
    assert press(bot, BETO, "crear", reply_to_message=original) == "Creado: TCK-2"


def test_telegram_joins_with_the_photos(office, bot):
    item = office.ticket("El checkout no funciona")
    original = {**photo(50), "caption": "No anda el checkout"}
    bot.handle({"message": original})
    press(bot, test_telegram.ANA, f"sumarme:{item['id']}", reply_to_message=original)
    (upload,) = office.plane.uploads
    assert upload["item"] == item["id"] and '<image-component src="b50"' in office.comments(item)[-1]


def test_telegram_cannot_join_a_closed_one(office, bot, chat):
    item = office.ticket("El checkout no funciona")
    original = message(BETO, "No anda el checkout")
    bot.handle({"message": original})
    office.move(item, "completed")
    answer = press(bot, BETO, f"sumarme:{item['id']}", reply_to_message=original)
    assert answer == "Ese ticket ya se cerró. Si sigue pasando, creá uno nuevo."
    buttons = chat.last("editMessageReplyMarkup")["reply_markup"]["inline_keyboard"][0]
    assert [button["callback_data"] for button in buttons] == ["crear", "cancelar"]
    assert office.service.store.followers(item["id"]) == []
