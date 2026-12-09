# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la página donde quien pidió un ticket dice si quedó bien, para quien no usa telegram."""

from __future__ import annotations

import hmac
import html
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from . import layout
from .assignment import OPEN_GROUPS

if TYPE_CHECKING:
    from .service import TicketService

PAGE = Path(__file__).with_name("feedback.html")
WHERE = "la página de conformidad"

# se contesta con un botón de un formulario común: abrir el link no cambia nada, por si algo lo abre solo
QUESTION = """<form method="post" class="botones">
        <button formaction="?respuesta=bien">👍 Sí, quedó bien</button>
        <button formaction="?respuesta=sigue" class="secundario">👎 Sigue igual</button>
      </form>"""


def _answer(text: str) -> str:
    return f'<p class="respuesta" role="status">{html.escape(text)}</p>'


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()

    def checked(item_id: str, person: str, signature: str) -> TicketService:
        service = get_service()
        expected = service.feedback_signature(item_id, person)
        if not service.link_secret or not hmac.compare_digest(expected, signature):
            raise HTTPException(status_code=404)
        return service

    def page(service: TicketService, item_id: str, body: str) -> str:
        item = service.plane.get_work_item(service.context().project_id, item_id)
        created = service.created(item)
        ticket = (
            f'<a href="{html.escape(created["url"])}">{html.escape(created["ref"])}</a> '
            f"{html.escape(item.get('name') or '')}"
        )
        page = PAGE.read_text(encoding="utf-8").replace("{{ticket}}", ticket).replace("{{body}}", body)
        return layout.fill(page, service, "")

    def state_now(service: TicketService, item_id: str, person: str) -> str | None:
        """lo que ya pasó con el ticket, si no hay nada que preguntar."""
        found = service.store.feedback(item_id)
        if found and found.good is not None:
            return "Ya contestaste: " + ("quedó bien. ¡Gracias!" if found.good else "sigue igual, y se volvió a abrir.")
        item = service.plane.get_work_item(service.context().project_id, item_id)
        if service.state_group(item) in OPEN_GROUPS:
            return "Este ticket está abierto otra vez: te van a volver a preguntar cuando se resuelva."
        return None

    # la página con los dos botones para quien no tiene telegram. el link va firmado para que nadie conteste por otro
    @routes.get("/conformidad/{item_id}/{person}/{signature}", response_class=HTMLResponse)
    def show(item_id: str, person: str, signature: str) -> str:
        service = checked(item_id, person, signature)
        done = state_now(service, item_id, person)
        return page(service, item_id, _answer(done) if done else QUESTION)

    @routes.post("/conformidad/{item_id}/{person}/{signature}", response_class=HTMLResponse)
    def answer(item_id: str, person: str, signature: str, respuesta: Literal["bien", "sigue"]) -> str:
        service = checked(item_id, person, signature)
        done = state_now(service, item_id, person)
        if done:
            return page(service, item_id, _answer(done))
        if respuesta == "bien":
            text = service.confirm(item_id, person)
        else:
            text = service.reopen(item_id, person, WHERE)
        return page(service, item_id, _answer(text))

    return routes
