# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""manda mensajes cortos al chat del equipo por un webhook entrante."""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)


class ChatNotifier:
    def __init__(self, kind: str, url: str, transport: httpx.BaseTransport | None = None):
        self.kind = kind
        self.url = url
        self._http = httpx.Client(timeout=10.0, transport=transport)

    @property
    def enabled(self) -> bool:
        return self.kind != "none" and bool(self.url)

    def send(self, text: str) -> None:
        if not self.enabled:
            return
        payload = {"content": text} if self.kind == "discord" else {"text": text}
        try:
            response = self._http.post(self.url, json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            # si el chat está caído, el ticket se tiene que procesar igual
            logger.warning("Chat notification failed: %s", exc)
