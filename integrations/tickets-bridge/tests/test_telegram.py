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
from bridge.absences import parse_absence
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
        if request.url.path.startswith("/file/"):
            return httpx.Response(200, content=b"contenido")
        self.calls.append((request.url.path.rsplit("/", 1)[-1], json.loads(request.content)))
        if self.calls[-1][0] == "getFile":
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "photos/1.jpg"}})
        return httpx.Response(200, json={"ok": True, "result": {}})

    def last(self, method: str) -> dict:
        return next(params for name, params in reversed(self.calls) if name == method)


@pytest.fixture
def office(config, plane, client) -> Office:
    config.teams[0].members[0].telegram_chat_id = str(ANA)
    config.teams[0].members[1].telegram_chat_id = str(BETO)
    config.notifications.kind = "telegram"  # así existe la etiqueta de trabado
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
    take, done, stuck = (data for _, data in ticket_buttons(item["id"]))
    assert max(len(take), len(done)) <= 64  # el máximo de telegram

    assert press(bot, BETO, take) == "TCK-1 tomado y en curso"
    assert item["assignees"] == [dev(office, 2)] and office.service.state_group(item) == "started"
    assert "dev2@tiendanegocio.com tomó este ticket" in office.comments(item)[-1]
    left = chat.last("editMessageReplyMarkup")["reply_markup"]["inline_keyboard"]
    assert [button["callback_data"] for button in left[0]] == [done, stuck]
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
    bot.handle({"message": message(ANA, "", sticker={})})
    assert "no lo entiendo" in chat.last("sendMessage")["text"]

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
            if method == "setMyCommands":
                return True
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


# -- fotos y archivos -----------------------------------------------------------------


def photo(number: int, **extra) -> dict:
    sizes = [{"file_id": f"{name}{number}", "file_unique_id": f"{name}{number}", "file_size": 9} for name in "ab"]
    return {**message(ANA, "", **extra), "message_id": number, "photo": sizes}


def test_photo_with_text_is_attached_to_the_new_ticket(office, bot, chat):
    office.service.plane._upload_url = "http://archivos:9000"
    original = {**photo(50), "caption": "No anda la web"}
    bot.handle({"message": original})
    assert "Con lo que adjuntaste" in chat.last("sendMessage")["text"]
    press(bot, ANA, "crear", reply_to_message=original)
    (upload,), (item,) = office.plane.uploads, office.plane.items[office.project_id]
    assert (upload["item"], upload["name"], upload["type"], upload["size"]) == (
        item["id"],
        "foto-50.jpg",
        "image/jpeg",
        9,
    )
    assert upload["external_id"] == "b50" and upload["confirmed"]  # la versión más grande
    assert upload["url"] == "http://archivos:9000/uploads"
    assert b"contenido" in upload["body"] and b"clave-del-archivo" in upload["body"]

    # la foto se ve en la descripción
    assert item["description_html"].endswith('status="uploaded"></image-component>')
    assert '<image-component src="b50"' in item["description_html"]
    # no pide una captura si ya la mandó, y ni la marca ni la foto cuentan como parte del pedido
    assert ticket_text(item) == "No anda la web"
    office.service.handle_event(created_event(item))
    assert not any("captura" in text for text in office.comments(item))
    assert "📎 Con archivos" in office.notifier.messages[-1]


def test_photos_first_and_text_later(office, bot, chat):
    for number in (51, 52):
        bot.handle({"message": photo(number, media_group_id="m")})
    assert len([name for name, _ in chat.calls if name == "sendMessage"]) == 1  # contesta una vez por álbum
    original = message(ANA, "No anda la web")
    bot.handle({"message": original})
    press(bot, ANA, "crear", reply_to_message=original)
    assert [u["external_id"] for u in office.plane.uploads] == ["b51", "b52"]

    # las fotos ya se usaron: el pedido siguiente no las lleva
    other = {**message(ANA, "Otra cosa"), "message_id": 60}
    bot.handle({"message": other})
    press(bot, ANA, "crear", reply_to_message=other)
    assert len(office.plane.uploads) == 2


def test_album_with_text(office, bot, chat):
    original = {**photo(50, media_group_id="m"), "caption": "No anda la web"}
    bot.handle({"message": original})
    bot.handle({"message": photo(51, media_group_id="m")})
    press(bot, ANA, "crear", reply_to_message=original)
    assert [u["external_id"] for u in office.plane.uploads] == ["b50", "b51"]


def test_files_in_a_comment_and_the_ones_that_cannot_be_copied(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 2))
    for number in (50, 51):
        bot.handle({"message": photo(number, media_group_id="m", **notice("🎫 TCK-1 x"))})
    assert [u["item"] for u in office.plane.uploads] == [item["id"]] * 2
    assert "Mandó una foto" in office.notifier.messages[-1]
    # las dos se ven en el ticket: la primera con el comentario y la otra del álbum, aparte y sin otro aviso
    comments = office.comments(item)
    assert sum("Mandó una foto" in text for text in comments) == 1
    assert 'src="b50"' in comments[-2] and 'src="b51"' in comments[-1] and "Mandó" not in comments[-1]
    assert sum("Mandó una foto" in text for text in office.notifier.messages) == 1

    def document(**extra) -> dict:
        file = {"file_id": "d", "file_unique_id": "d", "file_name": "x.bin", **extra}
        return {**message(ANA, "", **notice("🎫 TCK-1 x")), "document": file}

    bot.handle({"message": document(file_size=telegram.MAX_FILE + 1)})
    assert "x.bin pesa más de 5 MB" in chat.last("sendMessage")["text"]
    bot.handle({"message": document(mime_type="application/x-msdownload")})
    assert "Plane no acepta ese tipo" in chat.last("sendMessage")["text"]
    assert len(office.plane.uploads) == 2
    # un archivo que no es foto queda solo como adjunto
    bot.handle({"message": document(file_size=9, mime_type="application/pdf")})
    assert "Adjuntó un archivo" in office.comments(item)[-1] and "image-component" not in office.comments(item)[-1]


def test_photo_with_text_shows_in_the_comment(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 2))
    bot.handle({"message": {**photo(50, **notice("🎫 TCK-1 x")), "caption": "Así se ve"}})
    comment = office.comments(item)[-1]
    assert comment.index("Así se ve") < comment.index('<image-component src="b50"')
    assert 'status="uploaded"' in comment
    # el aviso a los demás lleva el texto, sin la etiqueta de la foto
    assert "Así se ve" in office.notifier.messages[-1] and "image-component" not in office.notifier.messages[-1]
    # la misma foto otra vez no se sube de nuevo, pero se ve igual
    bot.handle({"message": {**photo(50, **notice("🎫 TCK-1 x")), "message_id": 70}})
    assert len(office.plane.uploads) == 1 and 'src="b50"' in office.comments(item)[-1]


# -- ¿quedó resuelto? -----------------------------------------------------------------


def test_requester_confirms_or_reopens(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 2))
    office.move(item, "completed")
    assert office.notifier.chats[-1] == ["2"] and office.notifier.messages[-1].endswith("¿Quedó resuelto?")
    good, bad = (data for _, data in telegram.confirm_buttons(item["id"]))
    assert press(bot, BETO, good) == "¡Gracias por avisar!"
    assert "confirmó que quedó resuelto" in office.comments(item)[-1]

    assert press(bot, BETO, bad).startswith("TCK-1 abierto otra vez")
    assert office.service.state_group(item) == "started"
    assert office.notifier.chats[-1] == ["1"] and office.notifier.messages[-1].startswith("🔁 TCK-1 ")
    assert press(bot, BETO, bad) == "TCK-1 ya estaba abierto"


@pytest.mark.parametrize("requester", [1, 3])
def test_nobody_to_ask(office, requester):
    """lo pidió quien lo resolvió, o alguien sin telegram."""
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, requester))
    office.move(item, "completed")
    assert "Resuelto" in office.notifier.messages[-1] and "¿Quedó" not in office.notifier.messages[-1]


# -- me trabé -------------------------------------------------------------------------


def stuck(bot, chat, item, kind: str) -> str:
    press(bot, ANA, f"trabado:{item['id']}")
    options = chat.last("sendMessage")["reply_markup"]["inline_keyboard"][0]
    assert f"{kind}:{item['id']}" in [option["callback_data"] for option in options]
    press(bot, ANA, f"{kind}:{item['id']}")
    question = chat.last("sendMessage")
    assert question["reply_markup"] == {"force_reply": True}
    bot.handle({"message": message(ANA, "no <sé>", **notice(question["text"]))})
    return chat.last("sendMessage")["text"]


def test_missing_data_goes_to_the_requester_until_somebody_answers(office, bot, chat):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 2))
    office.move(item, "started")
    assert stuck(bot, chat, item, "dato") == "Listo, le avisé a dev2@tiendanegocio.com"
    assert "Trabado" in office.labels(item) and "no &lt;sé&gt;" in office.comments(item)[-1]
    assert office.notifier.chats[-1] == ["2"] and office.notifier.messages[-1].startswith("❓ TCK-1 ")
    office.service.clear_alerts(item)
    assert "Trabado" in office.labels(item)  # en curso sigue trabado

    # contesta respondiendo al aviso
    bot.handle({"message": message(BETO, "es tal", **notice(office.notifier.messages[-1]))})
    assert "Trabado" not in office.labels(item) and office.notifier.chats[-1] == ["1"]


def test_help_goes_to_the_team(office, bot, chat):
    item = office.ticket("El checkout no funciona", assignees=[dev(office, 1)], created_by=dev(office, 2))
    assert stuck(bot, chat, item, "ayuda") == "Listo, le avisé al equipo"
    assert office.notifier.chats[-1] == ["2", ""]  # dev3 no conectó su telegram
    press(bot, BETO, f"tomar:{item['id']}")
    assert "Trabado" not in office.labels(item) and item["assignees"] == [dev(office, 2)]

    stuck(bot, chat, item, "ayuda")
    office.move(item, "completed")
    assert "Trabado" not in office.labels(item)
    assert stuck(bot, chat, item, "ayuda") == "TCK-1 ya estaba cerrado"


# -- ausencias ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10/12 al 20/12", (date(2026, 12, 10), date(2026, 12, 20))),
        ("del 28/12 al 5/1", (date(2026, 12, 28), date(2027, 1, 5))),
        ("2/1 al 10/1", (date(2027, 1, 2), date(2027, 1, 10))),
        ("1-12 a 9-12", (date(2026, 12, 1), date(2026, 12, 9))),
        ("10/12/2026 al 20/12/2026", (date(2026, 12, 10), date(2026, 12, 20))),
        ("hoy", (date(2026, 12, 7), date(2026, 12, 7))),
        ("mañana", (date(2026, 12, 8), date(2026, 12, 8))),
        ("hasta el 20/12", (date(2026, 12, 7), date(2026, 12, 20))),
        ("hasta el 5/1", (date(2026, 12, 7), date(2027, 1, 5))),
        ("", None),
        ("la semana que viene", None),
        ("40/12", None),
        ("10 al 20/12", None),
        ("1/12/2026 al 2/12/2026", None),
        ("20/12/2026 al 10/12/2026", None),
    ],
)
def test_absence_dates(text, expected):
    found = parse_absence(text, date(2026, 12, 7))
    assert (found and (found.start, found.end)) == expected


def test_away_by_telegram_gets_no_tickets_until_back(office, bot, chat):
    bot.handle({"message": message(ANA, "/ausente@mi_bot 7/12 al 20/12")})
    assert "del 07/12/2026 al 20/12/2026" in chat.last("sendMessage")["text"]
    assert office.email(office.ticket("El checkout no funciona")) == "dev2@tiendanegocio.com"
    bot.handle({"message": message(BETO, "/ausente hoy")})
    assert office.ticket("Se cayó el sistema")["assignees"] in ([], [dev(office, 3)])
    bot.handle({"message": message(ANA, "/ausente")})
    assert "Ya avisaste: del 07/12/2026" in chat.last("sendMessage")["text"]

    bot.handle({"message": message(ANA, "/volvi")})
    assert office.service.store.absences("dev1@tiendanegocio.com") == []
    assert office.service.store.absences("dev2@tiendanegocio.com") != []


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
