# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""lo que las personas le escriben o le tocan al bot de telegram.

el servicio le pregunta a telegram si hay algo nuevo, así que no hace falta abrir el servidor a internet.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import httpx

from .notifier import TELEGRAM_API, Button, keyboard
from .plane_client import PlaneError

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

# telegram deja el pedido abierto este tiempo, y contesta apenas hay algo
POLL_SECONDS = 50
RETRY_SECONDS = 30
MAX_TITLE = 200

HELP = (
    "Escribime lo que necesitás y lo cargo como ticket. El primer renglón es el título.\n"
    "Para comentar en un ticket, respondé al aviso de ese ticket."
)
PLANE_DOWN = "No pude hablar con Plane. Probá de nuevo en un rato."


class TelegramError(RuntimeError):
    pass


class TelegramApi:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        self._url = f"{TELEGRAM_API}/bot{token}"
        self._http = httpx.Client(timeout=POLL_SECONDS + 15, transport=transport)

    def call(self, method: str, **params: Any) -> Any:
        # la dirección tiene la clave del bot, así que el error no puede arrastrarla al log
        try:
            answer = self._http.post(f"{self._url}/{method}", json=params).json()
        except (httpx.HTTPError, ValueError) as exc:
            raise TelegramError(f"{method}: {type(exc).__name__}") from None
        if not answer.get("ok"):
            raise TelegramError(f"{method}: {answer.get('description')}")
        return answer["result"]


def split_request(text: str) -> tuple[str, str]:
    """título y detalle: el primer renglón y el resto. si el título se corta, el detalle lleva todo."""
    title, _, details = text.strip().partition("\n")
    if len(title) > MAX_TITLE:
        return title[: MAX_TITLE - 1] + "…", text.strip()
    return title.strip(), details.strip()


def _text(message: dict[str, Any]) -> str:
    return (message.get("text") or message.get("caption") or "").strip()


class Bot:
    def __init__(self, service: TicketService, api: TelegramApi):
        self.service = service
        self.api = api

    def handle(self, update: dict[str, Any]) -> None:
        if "callback_query" in update:
            self._on_button(update["callback_query"])
        elif "message" in update:
            self._on_message(update["message"])
        elif "my_chat_member" in update:
            self._on_added(update["my_chat_member"])

    # -- mensajes ------------------------------------------------------------------

    def _on_added(self, change: dict[str, Any]) -> None:
        """lo agregaron a un grupo: dice el número, para usarlo como chat general."""
        chat = change["chat"]
        joined = change["new_chat_member"]["status"] in ("member", "administrator")
        if chat["type"] != "private" and joined and str(chat["id"]) != self.service.notifier.chat_id:
            self._send_group_number(chat)

    def _send_group_number(self, chat: dict[str, Any]) -> None:
        self._send(chat["id"], f"El número de este grupo es {chat['id']}. Va en TELEGRAM_CHAT_ID, en .env.")

    def _on_message(self, message: dict[str, Any]) -> None:
        chat, text = message["chat"], _text(message)
        private = chat["type"] == "private"
        if not private and re.match(r"/start\b", text):
            self._send_group_number(chat)
            return
        ref = self._replied_ticket(message)
        # en un grupo la gente charla de otras cosas
        if not private and not ref:
            return
        try:
            person = self.service.person_of_chat(str(message["from"]["id"]))
            if person is None:
                self._reply(message, self._unknown(message["from"]))
            elif not text:
                self._reply(message, "Por ahora solo entiendo texto. Las fotos y los archivos se suben desde Plane.")
            elif text.startswith("/"):
                self._reply(message, HELP)
            elif ref:
                self.service.comment_as(person, ref, text)
                self._reply(message, f"💬 Comentario agregado en {ref}")
            else:
                self._offer_ticket(message, text)
        except PlaneError as exc:
            logger.warning("Telegram message not processed: %s", exc)
            self._reply(message, f"No encontré {ref}." if exc.status_code == 404 and ref else PLANE_DOWN)
        except httpx.HTTPError:
            logger.exception("Telegram message not processed")
            self._reply(message, PLANE_DOWN)

    @staticmethod
    def _unknown(sender: dict[str, Any]) -> str:
        return (
            f"Hola {sender.get('first_name', '')}. Todavía no te tengo anotado.\n"
            f"Pasale este número a quien administra los tickets: {sender['id']}"
        )

    def _replied_ticket(self, message: dict[str, Any]) -> str | None:
        """el ticket del aviso al que está respondiendo. siempre figura en el primer renglón."""
        original = message.get("reply_to_message") or {}
        if not (original.get("from") or {}).get("is_bot"):
            return None
        first_line = _text(original).partition("\n")[0]
        found = re.search(rf"\b{re.escape(self.service.config.project.identifier)}-\d+\b", first_line)
        return found.group() if found else None

    def _offer_ticket(self, message: dict[str, Any], text: str) -> None:
        """pregunta antes de crear, para que un "gracias" no termine siendo un ticket."""
        title, _ = split_request(text)
        if len(title) < 3:
            self._reply(message, HELP)
            return
        attached = "" if message.get("text") else "\nLa foto o el archivo no se copia: subilo después desde Plane."
        # va como respuesta a su mensaje: al tocar el botón, telegram devuelve el texto original
        self._reply(
            message,
            f"¿Creo un ticket con esto?\n\n{title}{attached}",
            [("✅ Crear ticket", "crear"), ("❌ No", "cancelar")],
        )

    # -- botones -------------------------------------------------------------------

    def _on_button(self, query: dict[str, Any]) -> None:
        failed = True
        try:
            person = self.service.person_of_chat(str(query["from"]["id"]))
            answer = self._press(query, person) if person else self._unknown(query["from"])
            failed = person is None
        except PlaneError as exc:
            logger.warning("Telegram button failed: %s", exc)
            answer = "Ese ticket ya no existe." if exc.status_code == 404 else PLANE_DOWN
        except httpx.HTTPError:
            logger.exception("Telegram button failed")
            answer = PLANE_DOWN
        # telegram no acepta más de 200 letras. los errores se muestran en un cartel, para que no pasen de largo
        self._try("answerCallbackQuery", callback_query_id=query["id"], text=answer[:200], show_alert=failed)

    def _press(self, query: dict[str, Any], person: str) -> str:
        action, _, item_id = str(query.get("data") or "").partition(":")
        message = query.get("message")
        if not message:
            return "Ese mensaje es muy viejo. Hacelo desde Plane."
        if action == "cancelar":
            self._edit(message, "Listo, no creé nada.")
            return "No creé nada."
        if action == "crear":
            return self._create(message, person)
        if action not in ("tomar", "terminar"):
            return "Ese botón ya no sirve."
        if action == "tomar":
            answer, still_open = self.service.take(item_id, person)
        else:
            answer, still_open = self.service.finish(item_id, person), False
        left = [button for button in ticket_buttons(item_id) if still_open and button[1].startswith("terminar")]
        self._try(
            "editMessageReplyMarkup",
            chat_id=message["chat"]["id"],
            message_id=message["message_id"],
            reply_markup=keyboard(left),
        )
        if message["chat"]["type"] != "private":
            # en un grupo, que los demás sepan quién fue
            self._reply(message, f"{self.service.name_of(person)}: {answer}")
        return answer

    def _create(self, message: dict[str, Any], person: str) -> str:
        original = message.get("reply_to_message")
        if not original:
            return "No encuentro tu mensaje. Escribilo de nuevo."
        title, details = split_request(_text(original))
        # con el mismo número, tocar dos veces no crea dos tickets
        created = self.service.create_from_telegram(
            person, title, details, f"{message['chat']['id']}-{original['message_id']}"
        )
        self._edit(message, f"🎫 {created['ref']} ({created['url']}) {title}\nYa lo cargué a tu nombre.")
        return f"Creado: {created['ref']}"

    # -- envíos --------------------------------------------------------------------

    def _try(self, method: str, **params: Any) -> None:
        """si la respuesta no sale, lo que pidió la persona ya está hecho."""
        try:
            self.api.call(method, **params)
        except TelegramError as exc:
            logger.warning("Telegram answer failed: %s", exc)

    def _send(self, chat_id: int, text: str, **extra: Any) -> None:
        self._try("sendMessage", chat_id=chat_id, text=text, **extra)

    def _reply(self, message: dict[str, Any], text: str, buttons: list[Button] | None = None) -> None:
        extra = {"reply_markup": keyboard(buttons)} if buttons else {}
        target = {"message_id": message["message_id"], "allow_sending_without_reply": True}
        self._send(message["chat"]["id"], text, reply_parameters=target, **extra)

    def _edit(self, message: dict[str, Any], text: str) -> None:
        self._try("editMessageText", chat_id=message["chat"]["id"], message_id=message["message_id"], text=text)


def ticket_buttons(item_id: str) -> list[Button]:
    return [("▶️ Lo tomo", f"tomar:{item_id}"), ("✅ Terminado", f"terminar:{item_id}")]


def run_forever(get_service: Callable[[], TicketService], token: str, stop: threading.Event) -> None:
    api = TelegramApi(token)
    offset = 0
    while not stop.is_set():
        try:
            service = get_service()
            if service.config.notifications.kind != "telegram":
                return
            updates = api.call(
                "getUpdates",
                offset=offset,
                timeout=POLL_SECONDS,
                allowed_updates=["message", "callback_query", "my_chat_member"],
            )
        except TelegramError as exc:
            logger.warning("Telegram is not answering, will retry: %s", exc)
            stop.wait(RETRY_SECONDS)
            continue
        except Exception:
            logger.exception("Telegram bot stopped, will retry")
            stop.wait(RETRY_SECONDS)
            continue
        bot = Bot(service, api)
        for update in updates:
            # pedir desde el siguiente le confirma a telegram que este ya se vio
            offset = update["update_id"] + 1
            try:
                bot.handle(update)
            except Exception:
                logger.exception("Telegram update failed")
