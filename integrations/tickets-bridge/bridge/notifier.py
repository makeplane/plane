# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""manda mensajes cortos al chat del equipo.

para probarlo: ``python -m bridge.notifier``. con telegram, si todavía falta el
número de chat, muestra los que encontró.
"""

from __future__ import annotations

import logging
import sys

import httpx

from .config import BridgeConfig, Settings, load_config

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
# telegram rechaza los mensajes más largos
TELEGRAM_MAX_TEXT = 4096


class ChatNotifier:
    def __init__(self, kind: str, url: str, chat_id: str = "", transport: httpx.BaseTransport | None = None):
        self.kind = kind
        self.url = url
        self.chat_id = chat_id
        self._http = httpx.Client(timeout=10.0, transport=transport)

    @classmethod
    def from_settings(
        cls, config: BridgeConfig, settings: Settings, transport: httpx.BaseTransport | None = None
    ) -> ChatNotifier:
        kind, url = config.notifications.kind, settings.chat_webhook_url
        if kind == "telegram":
            token = settings.telegram_bot_token
            url = f"{TELEGRAM_API}/bot{token}/sendMessage" if token else ""
        return cls(kind, url, settings.telegram_chat_id, transport)

    @property
    def enabled(self) -> bool:
        return self.kind != "none" and bool(self.url) and (self.kind != "telegram" or bool(self.chat_id))

    def _payload(self, text: str) -> dict[str, str]:
        if self.kind == "telegram":
            return {"chat_id": self.chat_id, "text": text[:TELEGRAM_MAX_TEXT]}
        return {"content": text} if self.kind == "discord" else {"text": text}

    def send(self, text: str) -> bool:
        """devuelve si el mensaje salió. si el chat está caído, el ticket se tiene que procesar igual."""
        if not self.enabled:
            return False
        # la dirección tiene la clave del chat, así que nunca va al log
        try:
            response = self._http.post(self.url, json=self._payload(text))
        except httpx.HTTPError as exc:
            logger.warning("Chat notification failed: %s", type(exc).__name__)
            return False
        if response.is_error:
            logger.warning("Chat notification failed: %s %s", response.status_code, response.text[:200])
        return response.is_success


def telegram_chats(token: str, transport: httpx.BaseTransport | None = None) -> dict[str, str]:
    """los chats que le escribieron al bot o lo agregaron hace poco: número y nombre."""
    with httpx.Client(timeout=10.0, transport=transport) as http:
        answer = http.get(f"{TELEGRAM_API}/bot{token}/getUpdates").json()
    if not answer.get("ok"):
        raise ValueError(f"telegram respondió: {answer.get('description')}")
    found = [(update.get("message") or update.get("my_chat_member") or {}).get("chat") for update in answer["result"]]
    return {str(chat["id"]): chat.get("title") or chat.get("first_name") or "" for chat in found if chat}


def main() -> str | None:
    """manda un mensaje de prueba. devuelve el error, si hay."""
    settings = Settings.from_env()
    config = load_config(settings.config_path)
    notifier = ChatNotifier.from_settings(config, settings)
    if notifier.kind == "none":
        return "en config.yaml, notifications.kind está en none"
    if notifier.kind == "telegram" and notifier.url and not notifier.chat_id:
        try:
            chats = telegram_chats(settings.telegram_bot_token)
        except httpx.HTTPError as exc:
            return f"no se pudo hablar con telegram: {type(exc).__name__}"
        except ValueError as exc:
            return str(exc)
        if not chats:
            return "escribile algo al bot desde telegram y volvé a correr esto"
        print("poné uno de estos números en TELEGRAM_CHAT_ID, en .env:")
        for chat_id, name in chats.items():
            print(f"  {chat_id}  {name}")
        return None
    if not notifier.enabled:
        return "falta completar los datos del chat en .env"
    if not notifier.send("👋 Mensaje de prueba del sistema de tickets"):
        return "el chat no aceptó el mensaje"
    print("mensaje enviado")
    return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    sys.exit(main())
