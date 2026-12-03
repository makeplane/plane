# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""formulario simple para pedir algo sin entrar a plane."""

from __future__ import annotations

import html
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, StringConstraints

from .triage import FORM_SIGNATURE

if TYPE_CHECKING:
    from .service import TicketService

PAGE = Path(__file__).with_name("form.html")


class FormRequest(BaseModel):
    person: str
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] = ""
    due: date | None = None


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()

    def service_with_form() -> TicketService:
        service = get_service()
        if service.config.form is None:
            raise HTTPException(status_code=404)
        return service

    @routes.get("/", response_class=HTMLResponse)
    def show() -> str:
        service = service_with_form()
        people = sorted(service.context().people.items(), key=lambda person: person[1].lower())
        options = "".join(f'<option value="{html.escape(i)}">{html.escape(name)}</option>' for i, name in people)
        page = PAGE.read_text(encoding="utf-8")
        return page.replace("{{title}}", html.escape(service.config.form.title)).replace("{{people}}", options)

    # recibe solo json: así otra página web no puede mandar pedidos desde el navegador de alguien
    @routes.post("/pedidos")
    def send(data: FormRequest) -> dict[str, str]:
        from .service import FORM_SOURCE, mention

        service = service_with_form()
        ctx = service.context()
        if data.person not in ctx.people:
            raise HTTPException(status_code=422, detail="persona desconocida")
        details = "".join(f"<p>{html.escape(line)}</p>" for line in data.details.splitlines() if line.strip())
        payload = {
            "name": data.title,
            "description_html": f"{details}<p>{FORM_SIGNATURE} {mention(data.person)}</p>",
            "external_source": FORM_SOURCE,
        }
        if data.due:
            payload["target_date"] = data.due.isoformat()
        item = service.plane.create_work_item(ctx.project_id, payload)
        ref = f"{service.config.project.identifier}-{item['sequence_id']}"
        return {"ref": ref, "url": f"{service.plane_web_url}/{service.config.workspace_slug}/browse/{ref}/"}

    return routes
