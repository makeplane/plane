# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""formulario simple para pedir algo sin entrar a plane."""

from __future__ import annotations

import base64
import binascii
import hashlib
import html
import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, StringConstraints, field_validator

from .plane_client import PlaneError
from .telegram import MAX_FILE

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

PAGE = Path(__file__).with_name("form.html")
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


class FormRequest(SimilarQuery):
    person: str
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    due: date | None = None
    files: list[FormFile] = Field(default_factory=list, max_length=MAX_FILES)

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.details}".strip()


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

    def known_person(service: TicketService, data: FormRequest) -> None:
        if data.person not in service.context().people:
            raise HTTPException(status_code=422, detail="persona desconocida")

    # antes de crear: si ya hay uno abierto que parece lo mismo, la persona puede sumarse a ese
    @routes.post("/parecidos")
    def similar(data: SimilarQuery) -> dict[str, list[dict[str, str]]]:
        service = service_with_form()
        text = f"{data.title}\n{data.details}".strip()
        return {"similar": [service.similar_summary(ticket) for ticket in service.similar_open(text)]}

    # recibe solo json: así otra página web no puede mandar pedidos desde el navegador de alguien
    @routes.post("/pedidos")
    def send(data: FormRequest) -> dict[str, Any]:
        from .service import FORM_SOURCE

        service = service_with_form()
        known_person(service, data)
        extra = {"target_date": data.due.isoformat()} if data.due else {}
        item = service.create_request(data.person, data.title, data.details, FORM_SOURCE, bool(data.files), **extra)
        problems, images = upload(service, str(item["id"]), data.files)
        service.add_images_to_description(str(item["id"]), images)
        return {**service.created(item), "problems": problems}

    @routes.post("/pedidos/{item_id}/sumarme")
    def join(item_id: str, data: FormRequest) -> dict[str, Any]:
        service = service_with_form()
        known_person(service, data)
        if not service.can_join(item_id):
            raise HTTPException(status_code=404, detail="ese ticket ya se cerró")
        problems, images = upload(service, item_id, data.files)
        return {**service.join(data.person, item_id, data.text, images, where="el formulario"), "problems": problems}

    return routes
