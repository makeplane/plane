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


NOTHING = {"similar": [], "guide": None, "solved": None}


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
    summary = {
        "id": first["id"],
        "ref": "TCK-1",
        "name": "El checkout no funciona",
        "url": "http://plane.local/tienda/browse/TCK-1/",
    }
    assert found["similar"] == [summary] and found["solved"] is None
    assert web.post("/parecidos", json={"title": "Pedir sillas nuevas"}).json() == NOTHING
    # los cerrados ya no sirven para sumarse, pero sí como caso resuelto
    office.move(first, "completed")
    found = web.post("/parecidos", json={"title": "No anda el checkout"}).json()
    assert found["similar"] == [] and found["solved"] == {**summary, "how": ""}


def test_without_duplicates_settings_nothing_is_offered(office, web):
    office.ticket("El checkout no funciona")
    office.config.duplicates = None
    assert web.post("/parecidos", json={"title": "No anda el checkout"}).json()["similar"] == []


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
    assert [row[0]["callback_data"] for row in rows] == [f"sumarme:{item['id']}", "crear", "resuelto"]
    assert "💡 Probá esto primero (El checkout no funciona):\n1. Hacé una compra de prueba" in offer["text"]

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


# -- "¿probaste esto?" antes de crear --------------------------------------------------


def test_the_form_shows_what_to_try_first(office, web):
    found = web.post("/parecidos", json={"title": "Pago rechazado", "details": "pedido 7284"}).json()
    # a quien pide le tocan los pasos de "try_first", no los del equipo
    assert found["guide"] == {
        "title": "Pago rechazado",
        "steps": [
            "Fijate en el medio de pago el motivo del rechazo.",
            "Si es por fondos o datos de la tarjeta, ofrecele al cliente pagar con otro medio.",
        ],
    }
    # sin "try_first" van los pasos de siempre
    steps = web.post("/parecidos", json={"title": "No anda el checkout"}).json()["guide"]["steps"]
    assert steps[0].startswith("Hacé una compra de prueba")
    assert web.post("/parecidos", json={"title": "  "}).json() == NOTHING


def test_telegram_shows_what_to_try_first_and_can_skip_the_ticket(office, bot, chat):
    original = {**photo(50), "caption": "Pago rechazado en el pedido 7284"}
    bot.handle({"message": original})
    offer = chat.last("sendMessage")
    assert "💡 Probá esto primero (Pago rechazado):\n1. Fijate en el medio de pago" in offer["text"]
    assert "Puede que ya esté pedido" not in offer["text"]
    buttons = [row[0] for row in offer["reply_markup"]["inline_keyboard"]]
    assert [(b["text"], b["callback_data"]) for b in buttons] == [
        ("✅ No se resolvió, crear ticket", "crear"),
        ("👍 Se resolvió, no crear nada", "resuelto"),
    ]
    key = bot._files_key(original)
    assert office.service.store.get(key)

    assert press(bot, test_telegram.ANA, "resuelto", reply_to_message=original) == "No creé nada."
    assert chat.last("editMessageText")["text"] == "¡Bien! No hizo falta crear el ticket."
    assert office.service.store.get(key) is None and office.plane.items[office.project_id] == []


def test_telegram_points_to_a_solved_case(office, bot, chat):
    office.config.guides = []
    old = office.ticket("La impresora de etiquetas no imprime")
    office.move(old, "completed")
    bot.handle({"message": message(BETO, "No imprime la impresora de etiquetas")})
    text = chat.last("sendMessage")["text"]
    assert "🔎 Algo parecido ya se resolvió: TCK-1 La impresora de etiquetas no imprime (http://plane.local/" in text


def test_without_help_the_question_stays_simple(office, bot, chat):
    bot.handle({"message": message(BETO, "Pedir sillas nuevas")})
    rows = chat.last("sendMessage")["reply_markup"]["inline_keyboard"]
    assert [button["callback_data"] for row in rows for button in row] == ["crear", "cancelar"]


# -- tipos de pedido en el formulario ---------------------------------------------------


def test_the_page_carries_the_request_types(office, web):
    office.config.form.request_types[0].questions[0].placeholder = "</script><b>"
    page = web.get("/").text
    assert '"name": "Problema con un pedido de un cliente"' in page
    # un texto de la configuración no puede cerrar el script de la página
    assert "\\u003c/script>\\u003cb>" in page and "</script><b>" not in page


def test_answers_go_first_in_the_ticket(office, web):
    answers = {"Número de pedido": "7284", "Email del cliente": "ana@correo.com", "Otra": "no va"}
    data = request(office, kind="Problema con un pedido de un cliente", answers=answers, details="no le llegó")
    assert web.post("/pedidos", json=data).status_code == 200
    (item,) = office.plane.items[office.project_id]
    text = item["description_html"]
    assert text.index("Tipo de pedido") < text.index("Número de pedido: 7284") < text.index("Email del cliente")
    assert text.index("ana@correo.com") < text.index("no le llegó") and "no va" not in text


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "Pedido inventado"},
        {"kind": "Problema con un pedido de un cliente"},
        {"kind": "Problema con un pedido de un cliente", "answers": {"Número de pedido": "  "}},
    ],
)
def test_unknown_types_and_missing_answers_are_rejected(office, web, change):
    assert web.post("/pedidos", json=request(office, **change)).status_code == 422
    assert office.plane.items[office.project_id] == []


def test_joining_keeps_the_answers(office, web):
    item = office.ticket("El checkout no funciona")
    data = request(office, kind="Error en la tienda o el sistema", answers={"¿En qué página pasa?": "el checkout"})
    web.post(f"/pedidos/{item['id']}/sumarme", json=data)
    joined = office.comments(item)[-1]
    assert "Tipo de pedido: Error en la tienda o el sistema" in joined and "¿En qué página pasa?: el checkout" in joined


def test_request_types_must_have_unique_names_and_questions(config):
    from pydantic import ValidationError

    from bridge.config import FormConfig, RequestType

    question = {"label": "Número de pedido"}
    with pytest.raises(ValidationError):
        RequestType(name="Pedido", questions=[question, question])
    with pytest.raises(ValidationError):
        FormConfig(request_types=[{"name": "Pedido"}, {"name": "Pedido"}])
    with pytest.raises(ValidationError):
        RequestType(name="Pedido", questions=[{**question, "requerido": True}])
