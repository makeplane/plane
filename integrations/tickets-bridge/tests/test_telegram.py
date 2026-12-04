# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""comentarios, botones, pedidos por telegram y los tickets de cada mañana."""

from __future__ import annotations

import json
import threading
from datetime import date

import httpx
import pytest

from bridge import daily, jobs, telegram
from bridge.config import Absence, DailySummary
from bridge.telegram import Bot, TelegramApi, TelegramError, split_request, ticket_buttons
from bridge.triage import ticket_text

from .test_bridge import created_event
from .test_features import Office, at

# dev1 y dev2 conectaron su telegram; nadie más
ANA, BETO, STRANGER = 1, 2, 99
GROUP = {"id": -100, "type": "group"}


class FakeTelegram:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.url.path.rsplit("/", 1)[-1], json.loads(request.content)))
        return httpx.Response(200, json={"ok": True, "result": {}})

    def last(self, method: str) -> dict:
        return next(params for name, params in reversed(self.calls) if name == method)


@pytest.fixture
def office(config, plane, client) -> Office:
    config.teams[0].members[0].telegram_chat_id = str(ANA)
    config.teams[0].members[1].telegram_chat_id = str(BETO)
    office = Office(config, plane, client)
    office.notifier.chat_id = str(GROUP["id"])
    return office


@pytest.fixture
def chat() -> FakeTelegram:
    return FakeTelegram()


@pytest.fixture
def bot(office, chat) -> Bot:
    return Bot(office.service, TelegramApi("clave", httpx.MockTransport(chat.handle)))


def dev(office: Office, number: int) -> str:
    return office.plane.member_id(f"dev{number}@tiendanegocio.com")


def message(sender: int, text: str, chat: dict | None = None, **extra) -> dict:
    chat = chat or {"id": sender, "type": "private"}
    return {"message_id": 50, "chat": chat, "from": {"id": sender, "first_name": "Zoe"}, "text": text, **extra}


def press(bot: Bot, sender: int, data: str, chat: dict | None = None, **extra) -> str:
    shown = {**message(0, "aviso", chat or {"id": sender, "type": "private"}), **extra}
    bot.handle({"callback_query": {"id": "q", "from": {"id": sender}, "data": data, "message": shown}})
    return bot.api_calls.last("answerCallbackQuery")["text"]


@pytest.fixture(autouse=True)
def _calls(bot, chat):
    bot.api_calls = chat


def notice(text: str) -> dict:
    return {"reply_to_message": {"text": text, "from": {"is_bot": True}}}


# -- comentarios ----------------------------------------------------------------------


def comment(office: Office, item: dict, author: str, content: str, **extra) -> str:
    data = {"project": office.project_id, "issue": item["id"], "actor": author, "comment_html": content, **extra}
    return office.service.handle_event({"event": "issue_comment", "action": "created", "data": data})


def test_comment_reaches_everyone_involved_but_the_author(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 2))
    assert comment(office, item, dev(office, 2), "<p>¿Cómo va?</p><p>a &lt; b</p>") == "notified"
    assert office.notifier.chats[-1] == ["1"]
    text = office.notifier.messages[-1]
    assert text.startswith("💬 TCK-1 ") and "dev2@tiendanegocio.com comentó:\n\n¿Cómo va?\na < b\n" in text

    mention = f'<mention-component id="x" entity_identifier="{dev(office, 2)}" entity_name="user_mention">'
    comment(office, item, dev(office, 3), f"<p>{mention}</mention-component> mirá</p>")
    assert office.notifier.chats[-1] == ["1", "2"]
    assert "@dev2@tiendanegocio.com mirá" in office.notifier.messages[-1]

    comment(office, item, dev(office, 2), "<image-component></image-component>")
    assert "(una imagen o un archivo)" in office.notifier.messages[-1]


def test_comments_that_are_not_announced(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 1))
    sent = len(office.notifier.messages)
    assert comment(office, item, dev(office, 1), "<p>listo</p>") == "ignored"
    # los del propio servicio llevan su marca
    assert {c["external_source"] for c in office.plane.comments} == {"tickets-bridge"}
    assert comment(office, item, dev(office, 2), "<p>x</p>", external_source="tickets-bridge") == "ignored"
    office.config.notifications.notify_on = ["created"]
    assert comment(office, item, dev(office, 2), "<p>x</p>") == "ignored"
    assert len(office.notifier.messages) == sent


# -- botones --------------------------------------------------------------------------


def test_take_and_finish(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    take, done = (data for _, data in ticket_buttons(item["id"]))
    assert max(len(take), len(done)) <= 64  # el máximo de telegram

    assert press(bot, BETO, take) == "TCK-1 tomado y en curso"
    assert item["assignees"] == [dev(office, 2)] and office.service.state_group(item) == "started"
    assert "dev2@tiendanegocio.com tomó este ticket" in office.comments(item)[-1]
    left = chat.last("editMessageReplyMarkup")["reply_markup"]["inline_keyboard"]
    assert [button["callback_data"] for button in left[0]] == [done]
    assert press(bot, BETO, take) == "TCK-1 ya era tuyo y está en curso"

    assert press(bot, BETO, done) == "TCK-1 terminado"
    assert office.service.state_group(item) == "completed"
    assert chat.last("editMessageReplyMarkup")["reply_markup"] == {"inline_keyboard": []}
    assert press(bot, ANA, take) == press(bot, ANA, done) == "TCK-1 ya estaba cerrado"
    assert item["assignees"] == [dev(office, 2)]


def test_button_in_a_group_says_who_it_was(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 3)])
    press(bot, ANA, f"tomar:{item['id']}", GROUP)
    assert item["assignees"] == [dev(office, 1)]
    assert chat.last("sendMessage")["text"] == "dev1@tiendanegocio.com: TCK-1 tomado y en curso"


def test_strangers_and_deleted_tickets_change_nothing(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    before = dict(item)
    assert str(STRANGER) in press(bot, STRANGER, f"terminar:{item['id']}", GROUP)
    assert item == before and chat.last("answerCallbackQuery")["show_alert"]
    assert press(bot, ANA, "terminar:no-existe") == "Ese ticket ya no existe."


# -- mensajes -------------------------------------------------------------------------


def test_message_becomes_a_ticket_only_after_confirming(office, bot, chat):
    original = message(ANA, "No anda la web\nDesde <hoy>")
    bot.handle({"message": original})
    question = chat.last("sendMessage")
    assert "No anda la web" in question["text"] and question["reply_parameters"]["message_id"] == 50
    assert office.plane.items[office.project_id] == []

    press(bot, ANA, "cancelar", reply_to_message=original)
    assert office.plane.items[office.project_id] == []

    assert press(bot, ANA, "crear", reply_to_message=original) == "Creado: TCK-1"
    assert press(bot, ANA, "crear", reply_to_message=original) == "Creado: TCK-1"  # tocó dos veces
    (item,) = office.plane.items[office.project_id]
    assert ticket_text(item) == "No anda la web\nDesde <hoy>"
    # se clasifica como cualquiera, y el pedido es de la persona y no de la cuenta del servicio
    item["created_by"] = dev(office, 3)
    assert office.service.handle_event(created_event(item)) == "triaged"
    office.move(item, "completed")
    assert office.notifier.chats[-1] == [str(ANA)]


def test_replying_to_a_notice_comments_on_that_ticket(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 2))
    bot.handle({"message": message(ANA, "ya <va>", **notice("🎫 TCK-1 (http://x) Como TCK-9\nTCK-8"))})
    assert "dev1@tiendanegocio.com</strong> (desde Telegram):</p><p>ya &lt;va&gt;</p>" in office.comments(item)[-1]
    assert office.notifier.chats[-1] == ["2"] and "ya <va>" in office.notifier.messages[-1]
    assert chat.last("sendMessage")["text"] == "💬 Comentario agregado en TCK-1"

    bot.handle({"message": message(ANA, "hola", **notice("🎫 TCK-77 (http://x) Borrado"))})
    assert chat.last("sendMessage")["text"] == "No encontré TCK-77."


def test_other_messages(office, bot, chat):
    bot.handle({"message": message(STRANGER, "No anda la web")})
    assert "Hola Zoe" in chat.last("sendMessage")["text"] and "99" in chat.last("sendMessage")["text"]
    for text in ("/start", "ok"):
        bot.handle({"message": message(ANA, text)})
        assert chat.last("sendMessage")["text"] == telegram.HELP
    bot.handle({"message": message(ANA, "")})
    assert "solo entiendo texto" in chat.last("sendMessage")["text"]

    # en un grupo no se mete en la charla, pero dice el número si lo agregan
    count = len(chat.calls)
    bot.handle({"message": message(ANA, "No anda la web", GROUP)})
    joined = {"new_chat_member": {"status": "member"}}
    bot.handle({"my_chat_member": {"chat": GROUP, **joined}})  # ya es el general
    assert len(chat.calls) == count
    bot.handle({"my_chat_member": {"chat": {"id": -200, "type": "group"}, **joined}})
    assert "-200" in chat.last("sendMessage")["text"]


def test_plane_down_is_told_to_the_person(office, bot, chat, monkeypatch):
    def down(*_):
        raise httpx.ConnectError("x")

    monkeypatch.setattr(office.service.plane, "get_by_ref", down)
    monkeypatch.setattr(office.service.plane, "get_work_item", down)
    bot.handle({"message": message(ANA, "hola", **notice("🎫 TCK-1"))})
    assert chat.last("sendMessage")["text"] == telegram.PLANE_DOWN
    assert press(bot, ANA, "tomar:x") == telegram.PLANE_DOWN


def test_long_title_keeps_everything_in_the_details():
    assert split_request("  hola\n\nchau ") == ("hola", "chau")
    title, details = split_request("a" * 300)
    assert len(title) == telegram.MAX_TITLE and details == "a" * 300


def test_errors_do_not_show_the_token():
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"no se pudo conectar a {request.url}")

    with pytest.raises(TelegramError) as error:
        TelegramApi("clave-secreta", httpx.MockTransport(down)).call("getUpdates")
    assert "clave-secreta" not in str(error.value) and error.value.__suppress_context__


def test_one_bad_update_does_not_stop_the_rest(office, monkeypatch):
    office.config.notifications.kind = "telegram"
    stop, offsets, handled = threading.Event(), [], []

    class Api:
        def __init__(self, token):
            pass

        def call(self, method, **params):
            offsets.append(params["offset"])
            if len(offsets) == 2:
                stop.set()
                return []
            return [{"update_id": 7}, {"update_id": 8}]

    def handle(self, update):
        handled.append(update["update_id"])
        raise RuntimeError

    monkeypatch.setattr(telegram, "TelegramApi", Api)
    monkeypatch.setattr(Bot, "handle", handle)
    telegram.run_forever(lambda: office.service, "clave", stop)
    assert handled == [7, 8] and offsets == [0, 9]


# -- los tickets de hoy ---------------------------------------------------------------


def test_daily_summary_order_and_notes(office):
    mine = {"assignees": [dev(office, 1)]}
    office.ticket("Cambiar el dominio", **mine, priority="high", target_date="2026-12-20")
    office.ticket("Revisar el servidor", **mine, priority="high", target_date="2026-12-06")
    urgent = office.ticket("Mirar la base de datos", **mine, priority="urgent")
    office.move(urgent, "started")
    office.move(office.ticket("Terminado", **mine), "completed")
    text = daily.build(office.service, office.plane.items[office.project_id], dev(office, 1))
    assert text.startswith("☀️ Buen día, dev1@tiendanegocio.com. Tenés 3 tickets abiertos.")
    assert text.index("Empezá por este:\nTCK-3") < text.index("Urgente · en curso") < text.index("TCK-2")
    assert text.index("Alta · vencido") < text.index("TCK-1 ") < text.index("Alta · vence el 20/12")
    assert "TCK" not in text.partition("\n")[0]  # responder al resumen no comenta en ningún ticket

    for _ in range(12):
        office.ticket("Cambiar el dominio", **mine)
    text = daily.build(office.service, office.plane.items[office.project_id], dev(office, 1))
    assert text.count("browse/TCK-") == daily.MAX_TICKETS and text.endswith("y 5 más, en Plane.")


def test_daily_summary_goes_out_once_each_working_morning(office):
    office.config.daily_summary = DailySummary()
    office.config.reminders = {}
    for number in (1, 2, 3):
        office.ticket("Cambiar el dominio", assignees=[dev(office, number)])
    office.config.teams[0].members[1].away = [Absence(start=date(2026, 12, 9), end=date(2026, 12, 9))]

    def run(day: int, hour: int) -> list[list[str]]:
        office.clock = at(day, hour)
        before = len(office.notifier.chats)
        jobs.tick(office.service)
        pairs = zip(office.notifier.messages[before:], office.notifier.chats[before:], strict=True)
        return sorted(chats for text, chats in pairs if text.startswith("☀️"))

    assert run(8, 8) == []
    assert run(8, 9) == [["1"], ["2"]]
    assert run(8, 10) == []
    assert run(9, 9) == [["1"]]  # dev2 está de vacaciones
    assert run(10, 15) == []  # el servicio estuvo apagado toda la mañana
    assert run(12, 9) == []  # sábado
