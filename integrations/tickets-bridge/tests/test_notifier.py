# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""avisos por telegram, sin salir a internet."""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from bridge import jobs
from bridge import notifier as notifier_module
from bridge.config import Member, Settings
from bridge.notifier import TELEGRAM_MAX_TEXT, ChatNotifier, telegram_chats

from .test_features import Office, at

TOKEN = "123:clave-inventada"


def telegram(config, handler, token=TOKEN, chat_id="-100"):
    config.notifications.kind = "telegram"
    settings = Settings(
        plane_base_url="http://plane.local",
        plane_api_key="k",
        webhook_secret="s",
        telegram_bot_token=token,
        telegram_chat_id=chat_id,
    )
    return ChatNotifier.from_settings(config, settings, httpx.MockTransport(handler))


def test_telegram_message(config):
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True})

    notifier = telegram(config, handler)
    assert notifier.send("hola")
    assert str(sent[0].url) == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert json.loads(sent[0].content) == {"chat_id": "-100", "text": "hola"}

    notifier.send("a" * 5000)
    assert len(json.loads(sent[1].content)["text"]) == TELEGRAM_MAX_TEXT


@pytest.mark.parametrize("missing", [{"token": ""}, {"chat_id": ""}])
def test_telegram_without_credentials_sends_nothing(config, missing):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no tendría que mandar nada")

    notifier = telegram(config, handler, **missing)
    assert not notifier.enabled
    assert not notifier.send("hola")


def test_failures_do_not_raise_or_log_the_token(config, caplog):
    def rejected(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"ok": False, "description": "chat not found"})

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"no se pudo conectar a {request.url}")

    with caplog.at_level(logging.WARNING):
        assert not telegram(config, rejected).send("hola")
        assert not telegram(config, down).send("hola")
    assert "chat not found" in caplog.text
    assert "ConnectError" in caplog.text
    assert TOKEN not in caplog.text


def test_telegram_chats():
    updates = [
        {"message": {"chat": {"id": 7, "first_name": "Ana"}}},
        {"my_chat_member": {"chat": {"id": -100, "title": "Soporte"}}},
        {"edited_message": {}},
    ]
    answer = httpx.MockTransport(lambda _: httpx.Response(200, json={"ok": True, "result": updates}))
    assert telegram_chats(TOKEN, answer) == {"7": "Ana", "-100": "Soporte"}

    wrong = httpx.MockTransport(lambda _: httpx.Response(401, json={"ok": False, "description": "Unauthorized"}))
    with pytest.raises(ValueError, match="Unauthorized"):
        telegram_chats(TOKEN, wrong)


# -- a cada persona lo suyo -----------------------------------------------------------


@pytest.mark.parametrize(
    ("chats", "blocked", "expected"),
    [
        ([], "", ["-100"]),
        (["7"], "", ["7"]),
        (["7", "8", "7"], "", ["7", "8"]),
        (["7", ""], "", ["7", "-100"]),
        # si alguien bloqueó al bot, el aviso va al general
        (["7", "8"], "7", ["7", "8", "-100"]),
    ],
)
def test_private_chats(config, chats, blocked, expected):
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["chat_id"])
        return httpx.Response(403 if sent[-1] == blocked else 200, json={})

    assert telegram(config, handler).send("hola", chats)
    assert sent == expected


def test_other_chats_have_only_one_channel():
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    assert ChatNotifier("slack", "http://x", transport=httpx.MockTransport(handler)).send("hola", ["7", "8"])
    assert sent == [{"text": "hola"}]


def test_chat_number_works_without_quotes_in_yaml():
    assert Member.model_validate({"email": "a@b.com", "telegram_chat_id": 123}).telegram_chat_id == "123"


@pytest.fixture
def office(config, plane, client) -> Office:
    """dev1 y dev2 conectaron su telegram; dev3 no."""
    config.notifications.notify_on = ["created", "assigned", "completed"]
    config.teams[0].members[0].telegram_chat_id = "1"
    config.teams[0].members[1].telegram_chat_id = "2"
    return Office(config, plane, client)


def dev(office: Office, number: int) -> str:
    return office.plane.member_id(f"dev{number}@tiendanegocio.com")


def reassign(office: Office, item: dict, people: list[str], actor: str, field: str = "assignee_ids") -> str:
    activity = {"field": field, "old_value": item["assignees"], "new_value": people, "actor": {"id": actor}}
    item["assignees"] = people
    return office.service.handle_event({"event": "issue", "action": "updated", "data": item, "activity": activity})


def test_new_ticket_goes_to_whoever_got_it(office):
    item = office.ticket("El checkout no funciona")
    number = office.email(item)[3]
    assert office.notifier.chats == [[number]] and number in "12"

    # lo eligió a mano quien lo creó
    office.ticket("Cambiar el dominio", assignees=[dev(office, 1), dev(office, 3)])
    assert office.notifier.chats[-1] == ["1", ""]
    assert "Responsable: dev1@tiendanegocio.com, dev3@tiendanegocio.com" in office.notifier.messages[-1]

    office.config.auto_assign = False
    office.ticket("Revisar el servidor")
    assert office.notifier.chats[-1] == [] and "sin asignar" in office.notifier.messages[-1]


def test_reassigned_ticket_goes_only_to_the_new_person(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    office.notifier.chats.clear()

    assert reassign(office, item, [dev(office, 1), dev(office, 2)], actor=dev(office, 1)) == "notified"
    assert office.notifier.chats == [["2"]]
    assert "Ticket para dev2@tiendanegocio.com: TCK-" in office.notifier.messages[-1]
    assert "Lo asignó: dev1@tiendanegocio.com" in office.notifier.messages[-1]

    # sacar a alguien, tomarlo uno mismo o lo que asigna el propio servicio no avisan
    assert reassign(office, item, [dev(office, 2)], actor=dev(office, 1)) == "ignored"
    assert reassign(office, item, [dev(office, 3)], actor=dev(office, 3)) == "ignored"
    assert reassign(office, item, [dev(office, 1)], actor="servicio", field="assignees") == "ignored"
    office.config.notifications.notify_on = ["created"]
    assert reassign(office, item, [dev(office, 2)], actor=dev(office, 1)) == "ignored"
    assert len(office.notifier.chats) == 1


def test_resolved_goes_to_the_requester_and_forgotten_to_the_assignee(office):
    item = office.ticket("El checkout no funciona", assignees=[dev(office, 1)], created_by=dev(office, 2))
    office.clock = at(7, 12)
    jobs.tick(office.service)
    assert "Sin empezar" in office.notifier.messages[-1] and office.notifier.chats[-1] == ["1"]

    office.move(item, "completed")
    assert "Resuelto" in office.notifier.messages[-1] and office.notifier.chats[-1] == ["2"]


def test_command_shows_who_is_missing(config, monkeypatch, capsys):
    config.teams[0].members[0].telegram_chat_id = "7"
    ready = telegram(config, lambda _: httpx.Response(200, json={"ok": True}))
    monkeypatch.setattr(notifier_module, "load_config", lambda _: config)
    monkeypatch.setattr(notifier_module.ChatNotifier, "from_settings", lambda *_: ready)
    monkeypatch.setattr(notifier_module, "telegram_chats", lambda _: {"7": "Ana", "8": "Beto", "-100": "Soporte"})
    assert notifier_module.main() is None
    output = capsys.readouterr().out
    assert "8  Beto" in output and "Ana" not in output and "Soporte" not in output
