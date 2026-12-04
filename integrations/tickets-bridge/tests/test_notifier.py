# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""avisos por telegram, sin salir a internet."""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from bridge.config import Settings
from bridge.notifier import TELEGRAM_MAX_TEXT, ChatNotifier, telegram_chats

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
