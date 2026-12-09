# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la portada de las tarjetas del tablero: un color, un degradé o una imagen adjunta al ticket.

plane no tiene portadas en los tickets, así que se guardan acá (tabla covers) y la web las pinta arriba de cada
tarjeta (apps/web/components/tienda-negocio/card-cover.tsx). las cambia cualquiera del proyecto desde la tarjeta.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

import httpx
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from . import session
from .config import Settings
from .plane_client import PlaneError

if TYPE_CHECKING:
    from .service import TicketService

COLOR = re.compile(r"#[0-9a-fA-F]{6}")
# los degradés los define la web; acá solo se cuida que sea un nombre
GRADIENT = re.compile(r"[a-z0-9-]{1,32}")
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
METHODS = "GET, POST, OPTIONS"


class CoverChange(BaseModel):
    kind: Literal["color", "gradient", "image", "none"]
    value: str = Field(default="", max_length=300)


def valid(item_id: str, change: CoverChange) -> bool:
    """la imagen tiene que ser un adjunto de ese mismo ticket, con la dirección que da plane."""
    if change.kind == "color":
        return bool(COLOR.fullmatch(change.value))
    if change.kind == "gradient":
        return bool(GRADIENT.fullmatch(change.value))
    if change.kind == "image":
        image = rf"/api/assets/v2/workspaces/[\w.-]+/projects/{UUID}/issues/{re.escape(item_id)}/attachments/{UUID}/"
        return bool(re.fullmatch(image, change.value))
    return True


def router(
    get_service: Callable[[], TicketService], settings: Settings, plane_transport: httpx.BaseTransport | None = None
) -> APIRouter:
    routes = APIRouter()

    # todas juntas: el tablero las pide una vez para todas las tarjetas
    @routes.get("/portadas")
    def covers(request: Request) -> JSONResponse:
        service = get_service()
        return session.with_cors(service, request, JSONResponse({"covers": service.store.covers()}))

    # el navegador pregunta antes de mandar json a otro puerto
    @routes.options("/portadas/{item_id}")
    def preflight(item_id: str, request: Request) -> JSONResponse:
        return session.with_cors(get_service(), request, JSONResponse({}), METHODS)

    @routes.post("/portadas/{item_id}")
    async def change(item_id: str, request: Request) -> JSONResponse:
        service = get_service()

        def answer(code: int, message: str) -> JSONResponse:
            return session.with_cors(service, request, JSONResponse({"message": message}, status_code=code), METHODS)

        try:
            wanted = CoverChange.model_validate_json(await request.body())
        except ValidationError:
            return answer(400, "No entendí qué portada poner.")
        if not valid(item_id, wanted):
            return answer(400, "Esa portada no sirve: tiene que ser un color, un degradé o una imagen del ticket.")
        # preguntarle a plane lleva un rato: va aparte para no frenar los demás pedidos
        person = await run_in_threadpool(session.person, settings, service, request, plane_transport)
        if person is None:
            return answer(401, "No pude ver quién sos. Volvé a entrar a Plane y probá de nuevo.")
        try:
            await run_in_threadpool(service.plane.get_work_item, service.context().project_id, item_id)
        except PlaneError:
            return answer(404, "No encontré ese ticket.")
        if wanted.kind == "none":
            service.store.delete_cover(item_id)
        else:
            service.store.set_cover(item_id, wanted.kind, wanted.value, person, service.now())
        return answer(200, "Listo")

    return routes
