# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""manda mensajes cortos al chat del equipo o, con telegram, al chat privado de cada persona.

para probarlo: ``python -m bridge.notifier``. lo que las personas le contestan al
bot de telegram está en ``telegram.py``.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterable, Sequence
from typing import Any

import httpx

from .config import BridgeConfig, Settings, load_config

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
# telegram rechaza los mensajes más largos
TELEGRAM_MAX_TEXT = 4096

# lo que dice y lo que le manda al bot cuando alguien lo toca
Button = tuple[str, str]


def keyboard(buttons: Sequence[Button], stacked: bool = False) -> dict[str, Any]:
    """botones de telegram, en un solo renglón o uno debajo del otro, para los textos largos."""
    row = [{"text": label, "callback_data": data} for label, data in buttons]
    if stacked:
        return {"inline_keyboard": [[button] for button in row]}
    return {"inline_keyboard": [row] if row else []}


# manda los avisos al chat general (telegram, slack, google chat, mattermost o discord)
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

    def _payload(self, text: str, chat_id: str, buttons: Sequence[Button]) -> dict[str, Any]:
        if self.kind == "telegram":
            extra = {"reply_markup": keyboard(buttons)} if buttons else {}
            return {"chat_id": chat_id, "text": text[:TELEGRAM_MAX_TEXT], **extra}
        return {"content": text} if self.kind == "discord" else {"text": text}

    def send(
        self, text: str, chats: Iterable[str] = (), buttons: Sequence[Button] = (), only_private: bool = False
    ) -> bool:
        """manda el mensaje a ``chats`` (uno vacío es el general) o, si no hay ninguno, al general.

        con ``only_private`` nunca va al general: quien no tiene chat privado no lo recibe.
        devuelve si el mensaje salió. si el chat está caído, el ticket se tiene que procesar igual.
        """
        if not self.enabled:
            return False
        # los otros chats son un solo canal: no tienen mensajes privados
        private = list(chats) if self.kind == "telegram" else []
        if only_private:
            private = [chat for chat in private if chat]
        targets = list(dict.fromkeys(chat or self.chat_id for chat in private))
        if not targets and not only_private:
            targets = [self.chat_id]
        results = [self._post(text, chat, buttons) for chat in targets]
        if all(results) or only_private:
            return bool(results) and all(results)
        # por ejemplo, alguien que bloqueó al bot: que el aviso no se pierda
        return self.chat_id not in targets and self._post(text, self.chat_id, buttons)

    def _post(self, text: str, chat_id: str, buttons: Sequence[Button]) -> bool:
        # la dirección tiene la clave del chat, así que nunca va al log
        try:
            response = self._http.post(self.url, json=self._payload(text, chat_id, buttons))
        except httpx.HTTPError as exc:
            logger.warning("Chat notification failed: %s", type(exc).__name__)
            return False
        if response.is_error:
            logger.warning("Chat notification failed: %s %s", response.status_code, response.text[:200])
        return response.is_success


def main() -> str | None:
    """manda un mensaje de prueba. devuelve el error, si hay."""
    settings = Settings.from_env()
    config = load_config(settings.config_path)
    notifier = ChatNotifier.from_settings(config, settings)
    if notifier.kind == "none":
        return "en config.yaml, notifications.kind está en none"
    if notifier.kind == "telegram" and notifier.url and not notifier.chat_id:
        return "falta TELEGRAM_CHAT_ID en .env: escribile al bot, que te contesta con tu número"
    if not notifier.enabled:
        return "falta completar los datos del chat en .env"
    if not notifier.send("👋 Mensaje de prueba del sistema de tickets"):
        return "el chat no aceptó el mensaje"
    print("mensaje enviado al chat general")
    return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    sys.exit(main())
