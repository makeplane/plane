# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""lo que las personas le escriben o le tocan al bot de telegram.

el servicio le pregunta a telegram si hay algo nuevo, así que no hace falta abrir el servidor a internet.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

import httpx

from .absences import describe, parse_absence
from .guidance import RESOLUTION_QUESTION
from .notifier import TELEGRAM_API, Button, keyboard
from .plane_client import PlaneError
from .worktime import local

if TYPE_CHECKING:
    from .service import TicketService
    from .store import Ticket

logger = logging.getLogger(__name__)

# telegram deja el pedido abierto este tiempo, y contesta apenas hay algo
POLL_SECONDS = 50
RETRY_SECONDS = 30
MAX_TITLE = 200

HELP = (
    "Escribime lo que necesitás y lo cargo como ticket. El primer renglón es el título.\n"
    "Para comentar en un ticket, respondé al aviso de ese ticket. En los dos casos podés mandar fotos y archivos.\n\n"
    "/mispedidos: cómo van los pedidos que hiciste\n"
    "/ausente 10/12 al 20/12: esos días no recibís tickets nuevos\n"
    "/volvi: borra las ausencias que avisaste"
)
COMMANDS = [
    {"command": "mispedidos", "description": "Cómo van los pedidos que hiciste"},
    {"command": "ausente", "description": "Avisar que no vas a estar: /ausente 10/12 al 20/12"},
    {"command": "volvi", "description": "Borrar las ausencias que avisaste"},
    {"command": "ayuda", "description": "Qué se puede hacer"},
]
ABSENCE_HELP = "Escribilo así: /ausente 10/12 al 20/12, /ausente mañana o /ausente hasta el 20/12"

# el tope de plane (FILE_SIZE_LIMIT)
MAX_FILE = 5 * 1024 * 1024
# cuánto espera el texto que acompaña a una foto mandada sola
FILES_WAIT_SECONDS = 600

# lo que se le pregunta a quien se trabó. la respuesta se reconoce por la pregunta, y el valor dice si falta un dato
STUCK_QUESTIONS = {
    "¿Qué dato te falta? Respondé a este mensaje.": True,
    "¿En qué necesitás ayuda? Respondé a este mensaje.": False,
}
PLANE_DOWN = "No pude hablar con Plane. Probá de nuevo en un rato."
# en /mispedidos: los demás se ven en la página
MAX_LISTED = 10


class TelegramError(RuntimeError):
    pass


@dataclass
class File:
    file_id: str
    # este no cambia si se reenvía el mismo archivo
    unique_id: str
    name: str
    mime: str
    size: int


class TelegramApi:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        self._url = f"{TELEGRAM_API}/bot{token}"
        self._files_url = f"{TELEGRAM_API}/file/bot{token}"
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

    def download(self, file_id: str) -> bytes:
        path = self.call("getFile", file_id=file_id)["file_path"]
        try:
            response = self._http.get(f"{self._files_url}/{path}")
        except httpx.HTTPError as exc:
            raise TelegramError(f"download: {type(exc).__name__}") from None
        if not response.is_success:
            raise TelegramError(f"download: {response.status_code}")
        return response.content


def split_request(text: str) -> tuple[str, str]:
    """título y detalle: el primer renglón y el resto. si el título se corta, el detalle lleva todo."""
    title, _, details = text.strip().partition("\n")
    if len(title) > MAX_TITLE:
        return title[: MAX_TITLE - 1] + "…", text.strip()
    return title.strip(), details.strip()


def _text(message: dict[str, Any]) -> str:
    return (message.get("text") or message.get("caption") or "").strip()


def files_of(message: dict[str, Any]) -> list[File]:
    """la foto o el archivo del mensaje. telegram manda uno por mensaje, también en los álbumes."""
    number = message["message_id"]
    if message.get("photo"):
        # viene en varios tamaños, del más chico al más grande
        found, name, mime = message["photo"][-1], f"foto-{number}.jpg", "image/jpeg"
    else:
        kind = next((k for k in ("document", "video", "audio", "voice") if message.get(k)), None)
        if kind is None:
            return []
        found = message[kind]
        extension, mime = {
            "video": ("mp4", "video/mp4"),
            "audio": ("mp3", "audio/mpeg"),
            "voice": ("ogg", "audio/ogg"),
        }.get(kind, ("bin", "application/octet-stream"))
        name, mime = found.get("file_name") or f"{kind}-{number}.{extension}", found.get("mime_type") or mime
    return [File(found["file_id"], found["file_unique_id"], name, mime, found.get("file_size") or 0)]


class Bot:
    def __init__(self, service: TicketService, api: TelegramApi):
        self.service = service
        self.api = api
        # fotos que llegaron sin texto, por chat, y cuándo llegó la última
        self._waiting: dict[int, tuple[float, list[File]]] = {}
        # un álbum llega como varios mensajes: en qué pedido va cada uno
        self._albums: dict[str, str] = {}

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

    # lo que le escriben al bot. el primer renglón es el título y el resto el detalle;
    # las fotos y archivos se adjuntan (hasta 5 mb). responder a un aviso deja el texto como comentario.
    # solo le hace caso a quien tiene su telegram_chat_id en config.yaml
    def _on_message(self, message: dict[str, Any]) -> None:
        chat, text = message["chat"], _text(message)
        private = chat["type"] == "private"
        if not private and re.match(r"/start\b", text):
            self._send_group_number(chat)
            return
        ref, missing_data = self._replied_ticket(message)
        # en un grupo la gente charla de otras cosas
        if not private and not ref:
            return
        try:
            person = self.service.person_of_chat(str(message["from"]["id"]))
            if person is None:
                self._reply(message, self._unknown(message["from"]))
            elif text.startswith("/"):
                self._reply(message, self._command(text, person))
            elif not text and not files_of(message):
                self._reply(message, "Eso no lo entiendo. Mandame texto, fotos o archivos.")
            elif ref and text and self._answers_resolution(message):
                self._reply(message, self.service.save_resolution(person, ref, text))
            elif ref and missing_data is not None and text:
                self._reply(message, self.service.report_stuck(person, ref, text, missing_data))
            elif ref:
                self._comment(message, text, person, ref)
            elif text:
                self._offer_ticket(message, text)
            else:
                self._keep_files(message)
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

    def _command(self, text: str, person: str) -> str:
        command, _, rest = text.partition(" ")
        command = command.partition("@")[0].lower()
        email = self.service.email_of(person)
        if command == "/mispedidos":
            return self._my_requests(person)
        if command == "/volvi":
            self.service.store.delete_absences(email)
            return "¡Hola de nuevo! Ya podés recibir tickets."
        if command != "/ausente":
            return HELP
        today = local(self.service.config.work_hours, self.service.now()).date()
        absence = parse_absence(rest, today)
        if absence is None:
            current = [describe(a) for a in self.service.store.absences(email) if a.end >= today]
            return ABSENCE_HELP + (f"\n\nYa avisaste: {', '.join(current)}." if current else "")
        self.service.store.add_absence(email, absence)
        return (
            f"🏖️ Anotado: {describe(absence)} no te llegan tickets nuevos. Los que ya tenés siguen a tu nombre.\n"
            "Si cambia algo, /volvi lo borra."
        )

    def _my_requests(self, person: str) -> str:
        found = self.service.requests_of(person)
        if not found:
            return "No tenés pedidos abiertos ni cerrados en los últimos 30 días."
        lines = []
        for request in found[:MAX_LISTED]:
            who = ", ".join(request["assignees"]) or "nadie todavía"
            lines.append(f"• {request['status']}: {request['ref']} {request['name']}\n   Lo tiene: {who}")
        more = f"\n\ny {len(found) - MAX_LISTED} más." if len(found) > MAX_LISTED else ""
        link = f"\n\nTodos: {self.service.bridge_web_url}/mispedidos" if self.service.bridge_web_url else ""
        return "📋 Tus pedidos\n\n" + "\n".join(lines) + more + link

    def _comment(self, message: dict[str, Any], text: str, person: str, ref: str) -> None:
        album, files = message.get("media_group_id"), files_of(message)
        more = album is not None and album in self._albums
        if more and not text:
            item_id = self._albums[album]
            problems, images = self._copy_files(item_id, files)
            self.service.add_images(item_id, person, images)
        else:
            # primero se suben los archivos, así las fotos se ven dentro del comentario
            item_id = self.service.item_id_of(ref)
            problems, images = self._copy_files(item_id, files)
            empty = "📷 Mandó una foto." if images else "📎 Adjuntó un archivo."
            self.service.comment_as(person, ref, text or empty, images)
        if album:
            self._remember_album(album, item_id)
        if problems or not more:
            self._reply(message, f"💬 Comentario agregado en {ref}{problems}")

    def _remember_album(self, album: str, where: str) -> None:
        if len(self._albums) > 100:
            self._albums.clear()
        self._albums[album] = where

    def _keep_files(self, message: dict[str, Any]) -> None:
        """una foto sin texto: si es de un álbum ya ofrecido se suma ahí y, si no, espera a que cuente qué pasa."""
        chat, album = message["chat"]["id"], message.get("media_group_id")
        if self._albums.get(album):
            key = self._albums[album]
            saved = json.loads(self.service.store.get(key) or "[]")
            self.service.store.set(key, json.dumps([*saved, *(asdict(file) for file in files_of(message))]))
            return
        self._waiting[chat] = (time.monotonic(), [*self._waiting_files(chat), *files_of(message)])
        if album in self._albums:
            return
        if album:
            self._remember_album(album, "")
        self._reply(message, "📎 La tengo. Ahora contame qué pasa y la sumo al ticket.")

    def _waiting_files(self, chat: int) -> list[File]:
        arrived, files = self._waiting.get(chat, (0.0, []))
        return files if files and time.monotonic() - arrived < FILES_WAIT_SECONDS else []

    def _copy_files(self, item_id: str, files: list[File]) -> tuple[str, list[str]]:
        """adjunta los archivos al ticket. devuelve qué no se pudo, para la respuesta, y los ids de las fotos."""
        problems, images = [], []
        for file in files:
            if file.size > MAX_FILE:
                problems.append(f"{file.name} pesa más de 5 MB")
                continue
            try:
                content = self.api.download(file.file_id)
                asset_id = self.service.attach(item_id, file.name, file.mime, content, file.unique_id)
                if asset_id and file.mime.startswith("image/"):
                    images.append(asset_id)
            except (TelegramError, PlaneError, httpx.HTTPError) as exc:
                # el ticket ya está: que falle un archivo no puede taparlo
                reason = str(exc) if isinstance(exc, TelegramError | PlaneError) else type(exc).__name__
                logger.warning("File not copied to %s: %s", item_id, reason)
                refused = isinstance(exc, PlaneError) and exc.status_code == 400
                problems.append(
                    f"{file.name}: {'Plane no acepta ese tipo de archivo' if refused else 'no se pudo copiar'}"
                )
        return "".join(f"\n⚠️ {problem}. Subilo desde Plane." for problem in problems), images

    @staticmethod
    def _answers_resolution(message: dict[str, Any]) -> bool:
        """si está contestando la pregunta de cómo resolvió un ticket que se cerró."""
        first_line = _text(message.get("reply_to_message") or {}).partition("\n")[0]
        return first_line.startswith("✍️") and first_line.endswith(RESOLUTION_QUESTION)

    def _replied_ticket(self, message: dict[str, Any]) -> tuple[str | None, bool | None]:
        """el ticket del aviso al que está respondiendo, que siempre figura en el primer renglón.

        si era la pregunta de "me trabé", dice también si le falta un dato.
        """
        original = message.get("reply_to_message") or {}
        if not (original.get("from") or {}).get("is_bot"):
            return None, None
        first_line = _text(original).partition("\n")[0]
        found = re.search(rf"\b{re.escape(self.service.config.project.identifier)}-\d+\b", first_line)
        asked = next((missing for text, missing in STUCK_QUESTIONS.items() if first_line.endswith(text)), None)
        return (found.group() if found else None), asked if first_line.startswith("✍️") else None

    # antes de crear muestra la guía, el caso resuelto y los parecidos, si hay
    def _offer_ticket(self, message: dict[str, Any], text: str) -> None:
        """pregunta antes de crear, para que un "gracias" no termine siendo un ticket."""
        title, _ = split_request(text)
        if len(title) < 3:
            self._reply(message, HELP)
            return
        chat, album = message["chat"]["id"], message.get("media_group_id")
        files = self._waiting_files(chat) + files_of(message)
        self._waiting.pop(chat, None)
        key = self._files_key(message)
        if files:
            self.service.store.set(key, json.dumps([asdict(file) for file in files]))
        if album:
            self._remember_album(album, key)
        attached = "\n📎 Con lo que adjuntaste." if files else ""
        similar = self.service.similar_open(text)
        guide, solved = self.service.help_before_request(text)
        if not similar and not guide and not solved:
            # va como respuesta a su mensaje: al tocar el botón, telegram devuelve el texto original
            self._reply(
                message,
                f"¿Creo un ticket con esto?\n\n{title}{attached}",
                [("✅ Crear ticket", "crear"), ("❌ No", "cancelar")],
            )
            return
        # antes de crear: lo que puede probar primero, y si ya lo pidió otro, que se sume a ese
        extra = ""
        if guide:
            steps = "\n".join(f"{number}. {step}" for number, step in enumerate(guide.steps_for_requester, start=1))
            extra += f"\n\n💡 Probá esto primero ({guide.title}):\n{steps}"
        if solved:
            extra += f"\n\n🔎 Algo parecido ya se resolvió: {self._ticket_line(solved)}"
            if solved.resolution:
                extra += f"\nAsí se resolvió: {solved.resolution}"
        if similar:
            found = "\n".join(f"• {self._ticket_line(ticket)}" for ticket in similar)
            extra += f"\n\n👀 Puede que ya esté pedido:\n{found}\n\nSi es alguno de esos, sumate: te aviso cuando se resuelva."
        self._reply(
            message,
            f"¿Creo un ticket con esto?\n\n{title}{attached}{extra}",
            [
                *((f"🙋 Es {self.service.short_ref(ticket)}, sumarme", f"sumarme:{ticket.id}") for ticket in similar),
                ("✅ Es otra cosa, crear ticket" if similar else "✅ No se resolvió, crear ticket", "crear"),
                ("👍 Se resolvió, no crear nada" if guide or solved else "❌ No crear nada", "resuelto"),
            ],
            stacked=True,
        )

    def _ticket_line(self, ticket: Ticket) -> str:
        """número, título y link de un ticket, para listarlo en un mensaje."""
        line = f"{self.service.short_ref(ticket)} {ticket.name}"
        return f"{line} ({self.service.similar_summary(ticket)['url']})" if self.service.plane_web_url else line

    @staticmethod
    def _files_key(message: dict[str, Any]) -> str:
        return f"telegram_files:{message['chat']['id']}-{message['message_id']}"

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

    # los botones: lo tomo, terminado, me trabé, sumarme, quedó resuelto, sigue igual, crear y no crear
    def _press(self, query: dict[str, Any], person: str) -> str:
        action, _, item_id = str(query.get("data") or "").partition(":")
        message = query.get("message")
        if not message:
            return "Ese mensaje es muy viejo. Hacelo desde Plane."
        if action in ("cancelar", "resuelto"):
            if message.get("reply_to_message"):
                self.service.store.delete(self._files_key(message["reply_to_message"]))
            self._edit(
                message, "¡Bien! No hizo falta crear el ticket." if action == "resuelto" else "Listo, no creé nada."
            )
            return "No creé nada."
        if action == "crear":
            return self._create(message, person)
        if action == "sumarme":
            return self._join(message, person, item_id)
        if action == "trabado":
            ref = self.service.ref_of(item_id)
            options = [("❓ Me falta un dato", f"dato:{item_id}"), ("🙋 Necesito ayuda", f"ayuda:{item_id}")]
            self._reply(message, f"{ref}: ¿qué te frena?", options)
            return ""
        if action in ("dato", "ayuda"):
            question = next(text for text, missing in STUCK_QUESTIONS.items() if missing == (action == "dato"))
            self._set_buttons(message, [])
            self._send(
                message["chat"]["id"],
                f"✍️ {self.service.ref_of(item_id)}: {question}",
                reply_markup={"force_reply": True},
            )
            return ""
        left: list[Button] = []
        if action == "tomar":
            answer, still_open = self.service.take(item_id, person)
            left = ticket_buttons(item_id)[1:] if still_open else []
        elif action == "terminar":
            answer = self.service.finish(item_id, person)
        elif action == "bien":
            answer = self.service.confirm(item_id, person)
        elif action == "reabrir":
            answer = self.service.reopen(item_id, person)
        else:
            return "Ese botón ya no sirve."
        self._set_buttons(message, left)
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
        key = self._files_key(original)
        files = [File(**file) for file in json.loads(self.service.store.get(key) or "[]")]
        number = f"{message['chat']['id']}-{original['message_id']}"
        created = self.service.create_from_telegram(person, title, details, number, bool(files))
        problems, images = self._copy_files(created["id"], files)
        self.service.add_images_to_description(created["id"], images)
        self.service.store.delete(key)
        self._edit(message, f"🎫 {created['ref']} ({created['url']}) {title}\nYa lo cargué a tu nombre.{problems}")
        return f"Creado: {created['ref']}"

    def _join(self, message: dict[str, Any], person: str, item_id: str) -> str:
        """en vez de crear un repetido, su pedido y sus archivos van como comentario en el que ya estaba."""
        original = message.get("reply_to_message")
        if not original:
            return "No encuentro tu mensaje. Escribilo de nuevo."
        if not self.service.can_join(item_id):
            self._set_buttons(message, [("✅ Crear ticket", "crear"), ("❌ No", "cancelar")])
            return "Ese ticket ya se cerró. Si sigue pasando, creá uno nuevo."
        key = self._files_key(original)
        files = [File(**file) for file in json.loads(self.service.store.get(key) or "[]")]
        problems, images = self._copy_files(item_id, files)
        joined = self.service.join(person, item_id, _text(original), images)
        self.service.store.delete(key)
        self._edit(
            message,
            f"🙋 Te sumé a {joined['ref']} ({joined['url']}). Tu mensaje quedó como comentario y te aviso las "
            f"novedades.{problems}",
        )
        return f"Sumado a {joined['ref']}"

    # -- envíos --------------------------------------------------------------------

    def _try(self, method: str, **params: Any) -> None:
        """si la respuesta no sale, lo que pidió la persona ya está hecho."""
        try:
            self.api.call(method, **params)
        except TelegramError as exc:
            logger.warning("Telegram answer failed: %s", exc)

    def _send(self, chat_id: int, text: str, **extra: Any) -> None:
        self._try("sendMessage", chat_id=chat_id, text=text, **extra)

    def _reply(
        self, message: dict[str, Any], text: str, buttons: list[Button] | None = None, stacked: bool = False
    ) -> None:
        extra = {"reply_markup": keyboard(buttons, stacked)} if buttons else {}
        target = {"message_id": message["message_id"], "allow_sending_without_reply": True}
        self._send(message["chat"]["id"], text, reply_parameters=target, **extra)

    def _set_buttons(self, message: dict[str, Any], buttons: list[Button]) -> None:
        chat_id, message_id = message["chat"]["id"], message["message_id"]
        self._try("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id, reply_markup=keyboard(buttons))

    def _edit(self, message: dict[str, Any], text: str) -> None:
        self._try("editMessageText", chat_id=message["chat"]["id"], message_id=message["message_id"], text=text)


def ticket_buttons(item_id: str) -> list[Button]:
    return [
        ("▶️ Lo tomo", f"tomar:{item_id}"),
        ("✅ Terminado", f"terminar:{item_id}"),
        ("🆘 Me trabé", f"trabado:{item_id}"),
    ]


def confirm_buttons(item_id: str) -> list[Button]:
    """para quien pidió el ticket, cuando se resuelve."""
    return [("👍 Sí, gracias", f"bien:{item_id}"), ("👎 Sigue igual", f"reabrir:{item_id}")]


def run_forever(get_service: Callable[[], TicketService], token: str, stop: threading.Event) -> None:
    api = TelegramApi(token)
    bot: Bot | None = None
    offset = 0
    while not stop.is_set():
        try:
            service = get_service()
            if service.config.notifications.kind != "telegram":
                return
            if bot is None:
                # el menú que aparece al escribir "/"
                api.call("setMyCommands", commands=COMMANDS)
                bot = Bot(service, api)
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
        for update in updates:
            # pedir desde el siguiente le confirma a telegram que este ya se vio
            offset = update["update_id"] + 1
            try:
                bot.handle(update)
            except Exception:
                logger.exception("Telegram update failed")
