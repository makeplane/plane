# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""formulario simple para pedir algo sin entrar a plane."""

from __future__ import annotations

import base64
import binascii
import hashlib
import html
import json
import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, StringConstraints, field_validator

from . import layout
from .plane_client import PlaneError
from .telegram import MAX_FILE

if TYPE_CHECKING:
    from .config import FormConfig
    from .service import TicketService

logger = logging.getLogger(__name__)

PAGE = Path(__file__).with_name("form.html")
OTHER_PAGE = Path(__file__).with_name("pagina.html")
MAX_FILES = 5


class FormFile(BaseModel):
    """un archivo del pedido. viene en base64 dentro del json, para que el pedido siga siendo solo json."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    type: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    data: bytes

    @field_validator("data", mode="before")
    @classmethod
    def _decode(cls, value: Any) -> bytes:
        if not isinstance(value, str) or len(value) > MAX_FILE * 4 // 3 + 4:
            raise ValueError("el archivo pesa más de 5 MB")
        try:
            content = base64.b64decode(value, validate=True)
        except binascii.Error as exc:
            raise ValueError("el archivo no vino bien") from exc
        if not content or len(content) > MAX_FILE:
            raise ValueError("el archivo está vacío o pesa más de 5 MB")
        return content

    @property
    def mime(self) -> str:
        return self.type or "application/octet-stream"


class SimilarQuery(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
    details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] = ""


Answer = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class FormRequest(SimilarQuery):
    person: str
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    due: date | None = None
    files: list[FormFile] = Field(default_factory=list, max_length=MAX_FILES)
    # el tipo de pedido elegido y sus respuestas, por pregunta. vacío es "otra cosa"
    kind: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    answers: dict[Annotated[str, StringConstraints(max_length=120)], Answer] = Field(
        default_factory=dict, max_length=10
    )

    # si eligieron un tipo de pedido, sus respuestas van primero en la descripción
    def full_details(self, form: FormConfig) -> str:
        """el tipo y las respuestas van primero en el detalle, un renglón cada una, así se leen como datos.

        si falta una respuesta obligatoria o el tipo no existe, el pedido no vale.
        """
        if not self.kind:
            return self.details
        kind = form.request_type(self.kind)
        if kind is None:
            raise HTTPException(status_code=422, detail="tipo de pedido desconocido")
        missing = [q.label for q in kind.questions if q.required and not self.answers.get(q.label)]
        if missing:
            raise HTTPException(status_code=422, detail=f"falta contestar: {', '.join(missing)}")
        lines = [f"Tipo de pedido: {kind.name}"]
        lines += [f"{q.label}: {self.answers[q.label]}" for q in kind.questions if self.answers.get(q.label)]
        return "\n".join([*lines, self.details]).strip()


def upload(service: TicketService, item_id: str, files: list[FormFile]) -> tuple[list[str], list[str]]:
    """adjunta los archivos al ticket. devuelve los que no se pudieron, para avisar, y los ids de las fotos."""
    from .service import FORM_SOURCE

    problems, images = [], []
    for file in files:
        # el mismo archivo en el mismo ticket no se repite si se manda dos veces
        external_id = hashlib.sha256(item_id.encode() + file.data).hexdigest()[:32]
        try:
            asset_id = service.attach(item_id, file.name, file.mime, file.data, external_id, FORM_SOURCE)
        except (PlaneError, httpx.HTTPError) as exc:
            # el ticket ya está: que falle un archivo no puede taparlo
            logger.warning("File not attached to %s: %s", item_id, type(exc).__name__)
            refused = isinstance(exc, PlaneError) and exc.status_code == 400
            problems.append(f"{file.name}: {'Plane no acepta ese tipo de archivo' if refused else 'no se pudo subir'}")
            continue
        if asset_id and file.mime.startswith("image/"):
            images.append(asset_id)
    return problems, images


def page(service: TicketService, title: str, body: str, current: str) -> str:
    """mis pedidos y ayuda usan la misma página, con el estilo de plane como el formulario."""
    filled = OTHER_PAGE.read_text(encoding="utf-8").replace("{{title}}", html.escape(title)).replace("{{body}}", body)
    return layout.fill(filled, service, current)


def requests_html(service: TicketService, person: str | None) -> str:
    people = sorted(service.context().people.items(), key=lambda found: found[1].lower())
    options = "".join(
        f'<option value="{html.escape(i)}"{" selected" if i == person else ""}>{html.escape(name)}</option>'
        for i, name in people
    )
    chooser = (
        '<form method="get"><label>¿Quién sos?<select id="persona" name="persona">'
        f'<option value="">Elegí tu nombre</option>{options}</select></label>'
        "<noscript><button>Ver</button></noscript></form>"
    )
    if not person:
        return chooser
    if person not in service.context().people:
        raise HTTPException(status_code=404)
    found = service.requests_of(person)
    if not found:
        return chooser + '<p class="vacio">No tenés pedidos abiertos ni cerrados en los últimos 30 días.</p>'
    rows = []
    for request in found:
        who = ", ".join(request["assignees"]) or "nadie todavía"
        extra = " · te sumaste" if request["joined"] else ""
        rows.append(
            f'<li><span class="estado{"" if request["open"] else " cerrado"}">{html.escape(request["status"])}</span>'
            f'<a href="{html.escape(request["url"])}" target="_blank" rel="noopener noreferrer">'
            f"{html.escape(request['ref'])}</a> {html.escape(request['name'])}"
            f'<div class="detalle">Lo tiene: {html.escape(who)}{extra}</div></li>'
        )
    return chooser + f'<ul class="lista">{"".join(rows)}</ul>'


def help_html(service: TicketService) -> str:
    guides = [
        f"<details data-buscar><summary>{html.escape(guide.title)}</summary><ol>"
        + "".join(f"<li>{html.escape(step)}</li>" for step in guide.steps_for_requester)
        + "</ol></details>"
        for guide in service.config.guides
    ]
    solved = [
        f"<details data-buscar><summary>{html.escape(service.short_ref(ticket))} {html.escape(ticket.name)}</summary>"
        f"<p>{html.escape(ticket.resolution or '')}</p></details>"
        for ticket in service.solved_with_resolution()
    ]
    if not guides and not solved:
        return '<p class="vacio">Todavía no hay guías ni casos resueltos.</p>'
    body = '<label>Buscar<input id="buscar" type="search" placeholder="Por ejemplo: pago rechazado" /></label>'
    if guides:
        body += f"<section data-grupo><h2>Guías</h2>{''.join(guides)}</section>"
    if solved:
        body += f"<section data-grupo><h2>Cómo se resolvieron otros</h2>{''.join(solved)}</section>"
    return body + '<p id="nada" class="vacio" hidden>No encontré nada con eso. Si no está, hacé el pedido.</p>'


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()

    def service_with_form() -> TicketService:
        service = get_service()
        if service.config.form is None:
            raise HTTPException(status_code=404)
        return service

    # el formulario para pedir algo sin entrar a plane (la pantalla está en form.html).
    # acepta hasta 5 archivos y se pueden pegar capturas con ctrl+v. no pide contraseña: solo para la red de la oficina
    @routes.get("/", response_class=HTMLResponse)
    def show() -> str:
        service = service_with_form()
        people = sorted(service.context().people.items(), key=lambda person: person[1].lower())
        options = "".join(f'<option value="{html.escape(i)}">{html.escape(name)}</option>' for i, name in people)
        # "<" escapado: así el json no puede cerrar la etiqueta <script> en la que va
        kinds = json.dumps([kind.model_dump() for kind in service.config.form.request_types], ensure_ascii=False)
        page = PAGE.read_text(encoding="utf-8")
        page = (
            page.replace("{{title}}", html.escape(service.config.form.title))
            .replace("{{people}}", options)
            .replace("{{types}}", kinds.replace("<", "\\u003c"))
        )
        return layout.fill(page, service, "/")

    # mis pedidos: cómo van los pedidos de una persona, sin entrar a plane. no pide contraseña, como el formulario
    @routes.get("/mispedidos", response_class=HTMLResponse)
    def my_requests(persona: str | None = None) -> str:
        service = service_with_form()
        return page(service, "Mis pedidos", requests_html(service, persona or None), "/mispedidos")

    # ayuda: las guías y cómo se resolvieron otros casos, con un buscador. para mirar antes de pedir
    @routes.get("/ayuda", response_class=HTMLResponse)
    def help_page() -> str:
        service = service_with_form()
        return page(service, "Ayuda", help_html(service), "/ayuda")

    def known_person(service: TicketService, data: FormRequest) -> None:
        if data.person not in service.context().people:
            raise HTTPException(status_code=422, detail="persona desconocida")

    # antes de crear: si ya hay uno abierto que parece lo mismo, la persona puede sumarse a ese; y si hay una
    # guía o un caso parecido ya resuelto, puede probar eso primero
    @routes.post("/parecidos")
    def similar(data: SimilarQuery) -> dict[str, Any]:
        service = service_with_form()
        text = f"{data.title}\n{data.details}".strip()
        guide, solved = service.help_before_request(text)
        return {
            "similar": [service.similar_summary(ticket) for ticket in service.similar_open(text)],
            "guide": {"title": guide.title, "steps": guide.steps_for_requester} if guide else None,
            "solved": {**service.similar_summary(solved), "how": solved.resolution or ""} if solved else None,
        }

    # recibe solo json: así otra página web no puede mandar pedidos desde el navegador de alguien
    @routes.post("/pedidos")
    def send(data: FormRequest) -> dict[str, Any]:
        from .service import FORM_SOURCE

        service = service_with_form()
        known_person(service, data)
        extra = {"target_date": data.due.isoformat()} if data.due else {}
        details = data.full_details(service.config.form)
        item = service.create_request(data.person, data.title, details, FORM_SOURCE, bool(data.files), **extra)
        problems, images = upload(service, str(item["id"]), data.files)
        service.add_images_to_description(str(item["id"]), images)
        return {**service.created(item), "problems": problems}

    @routes.post("/pedidos/{item_id}/sumarme")
    def join(item_id: str, data: FormRequest) -> dict[str, Any]:
        service = service_with_form()
        known_person(service, data)
        if not service.can_join(item_id):
            raise HTTPException(status_code=404, detail="ese ticket ya se cerró")
        text = f"{data.title}\n{data.full_details(service.config.form)}".strip()
        problems, images = upload(service, item_id, data.files)
        return {**service.join(data.person, item_id, text, images, where="el formulario"), "problems": problems}

    return routes
