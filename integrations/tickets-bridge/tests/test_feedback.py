# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la pregunta de "¿quedó resuelto?", sus números y las respuestas rápidas."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from bridge import dashboard, telegram
from bridge.app import bridge_url_from, create_app
from bridge.config import QuickReply, Settings

from . import test_telegram
from .test_features import at
from .test_telegram import BETO, dev, press

# la misma oficina, con telegram, que usan los tests del bot
office, bot, chat, _calls = test_telegram.office, test_telegram.bot, test_telegram.chat, test_telegram._calls

SECRET = "clave-del-webhook"


@pytest.fixture
def web(office) -> TestClient:
    office.service.bridge_web_url = "http://servidor:8090"
    office.service.link_secret = SECRET
    settings = Settings(plane_base_url="http://p", plane_api_key="k", webhook_secret=SECRET)
    return TestClient(create_app(service=office.service, settings=settings))


def resolved(office, requester: int, name: str = "Cambiar el dominio") -> dict:
    item = office.ticket(name, assignees=[dev(office, 1)], created_by=dev(office, requester))
    office.move(item, "completed")
    return item


def link_in(office, item: dict) -> str:
    found = re.search(r'href="http://servidor:8090(/conformidad/[^"]+)"', office.comments(item)[-1])
    assert found, office.comments(item)[-1]
    return found.group(1)


# -- por telegram ---------------------------------------------------------------------


def test_telegram_answers_are_saved(office, bot):
    item = resolved(office, 2)
    assert office.service.store.feedback(item["id"]).good is None
    good, bad = (data for _, data in telegram.confirm_buttons(item["id"]))
    press(bot, BETO, good)
    assert office.service.store.feedback(item["id"]).good is True
    # cambió de idea: vale la última
    press(bot, BETO, bad)
    assert office.service.store.feedback(item["id"]).good is False


def test_resolved_again_asks_again(office, bot):
    item = resolved(office, 2)
    press(bot, BETO, f"reabrir:{item['id']}")
    office.move(item, "completed")
    assert office.service.store.feedback(item["id"]).good is None
    assert office.notifier.messages[-1].endswith("¿Quedó resuelto?")


@pytest.mark.parametrize("requester", [1, None])
def test_nobody_is_asked(office, web, requester):
    """lo resolvió quien lo pidió, o lo creó el servicio: no hay a quién preguntarle."""
    fields = {"created_by": dev(office, requester)} if requester else {"external_source": "tickets-recurrentes"}
    item = office.ticket("Revisar el stock", assignees=[dev(office, 1)], **fields)
    office.move(item, "completed")
    assert office.service.store.feedback(item["id"]) is None
    assert not any("conformidad" in comment for comment in office.comments(item))


# -- por la página, para quien no tiene telegram --------------------------------------


def test_without_telegram_the_question_goes_to_plane(office, web):
    item = resolved(office, 3)
    question = office.comments(item)[-1]
    assert f'entity_identifier="{dev(office, 3)}"' in question and "¿quedó resuelto?" in question
    path = link_in(office, item)

    page = web.get(path)
    assert page.status_code == 200 and "TCK-1" in page.text and "Sigue igual" in page.text
    assert "{{" not in page.text

    done = web.post(f"{path}?respuesta=bien")
    assert "¡Gracias por avisar!" in done.text
    assert office.service.store.feedback(item["id"]).good is True
    assert "confirmó que quedó resuelto" in office.comments(item)[-1]
    # con una vez alcanza
    again = web.post(f"{path}?respuesta=sigue")
    assert "Ya contestaste" in again.text and office.service.state_group(item) == "completed"


def test_still_broken_from_the_page_reopens(office, web):
    item = resolved(office, 3)
    done = web.post(f"{link_in(office, item)}?respuesta=sigue")
    assert "abierto otra vez" in done.text and "dejá un comentario" in done.text
    assert office.service.state_group(item) == "started"
    assert "desde la página de conformidad" in office.comments(item)[-1]
    assert office.service.store.feedback(item["id"]).good is False


def test_links_cannot_be_forged(office, web):
    item = resolved(office, 3)
    path = link_in(office, item)
    other_signature = path[:-1] + ("1" if path.endswith("0") else "0")
    for wrong in (other_signature, path.replace(dev(office, 3), dev(office, 2))):
        assert web.get(wrong).status_code == 404
        assert web.post(f"{wrong}?respuesta=bien").status_code == 404
    assert web.post(f"{path}?respuesta=otra").status_code == 422
    assert office.service.store.feedback(item["id"]).good is None
    # sin clave no hay links que valgan
    office.service.link_secret = ""
    assert web.get(path).status_code == 404


def test_opening_the_link_changes_nothing(office, web):
    item = resolved(office, 3)
    web.get(link_in(office, item))
    assert office.service.store.feedback(item["id"]).good is None


def test_without_a_web_address_nothing_is_posted(office):
    item = resolved(office, 3)
    assert office.service.store.feedback(item["id"]) is not None
    assert not any("conformidad" in comment for comment in office.comments(item))


def test_bridge_address_comes_from_plane():
    assert bridge_url_from("http://192.168.1.50") == "http://192.168.1.50:8090"
    assert bridge_url_from("http://localhost:3003/") == "http://localhost:8090"
    assert bridge_url_from("") == ""


# -- en los números -------------------------------------------------------------------


def test_numbers_count_the_answers(office, bot):
    office.clock = at(7, 10)
    first = resolved(office, 2, "El checkout no funciona")
    second = resolved(office, 2, "No anda el checkout del cliente")
    pending = resolved(office, 2, "Se cae el checkout")
    press(bot, BETO, f"bien:{first['id']}")
    press(bot, BETO, f"reabrir:{second['id']}")
    numbers = dashboard.build(office.service, 4)
    assert numbers.satisfied == "1 de 2"
    assert numbers.teams[0].satisfied == "1 de 2" and numbers.teams[1].satisfied == "—"
    assert office.service.store.feedback(pending["id"]).good is None


def test_numbers_page_shows_the_column(office, web):
    page = web.get("/numeros").text
    assert "Quedaron conformes" in page and page.count("<td>—</td>") >= len(office.config.teams)


# -- respuestas rápidas ---------------------------------------------------------------


def test_quick_replies(office, web):
    answer = web.get("/respuestas")
    assert answer.headers["access-control-allow-origin"] == "*"
    replies = answer.json()["replies"]
    assert replies[0] == {
        "title": "Pedir el número de pedido",
        "text": "Hola {nombre}, ¿me pasás el número de pedido? Así lo busco y te aviso.",
    }
    office.config.quick_replies = []
    assert web.get("/respuestas").json() == {"replies": []}


def test_quick_reply_titles_must_be_unique(config):
    data = config.model_dump()
    data["quick_replies"] = [{"title": "Hola", "text": "a"}, {"title": "Hola", "text": "b"}]
    with pytest.raises(ValidationError):
        type(config).model_validate(data)
    with pytest.raises(ValidationError):
        QuickReply(title="", text="algo")
