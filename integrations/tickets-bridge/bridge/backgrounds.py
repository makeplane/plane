# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""el fondo de todo el sistema que elige cada persona: un color, un degradé o una foto suya.

se guarda acá (tabla backgrounds) y es privado: cada uno ve y cambia solo el suyo, y la foto solo se le da a su
dueño. la web lo pinta detrás de todo (apps/web/components/tienda-negocio/app-background.tsx).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from . import session
from .config import Settings
from .covers import COLOR, GRADIENT

if TYPE_CHECKING:
    from .service import TicketService

METHODS = "GET, POST, OPTIONS"
# la web achica la foto antes de mandarla; esto es por si alguien la manda directo
MAX_IMAGE_BYTES = 4 * 1024 * 1024
# los primeros bytes de cada formato, para no guardar cualquier cosa como si fuera una foto
IMAGE_STARTS = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/webp": (b"RIFF",)}


class BackgroundChange(BaseModel):
    kind: Literal["color", "gradient", "none"]
    value: str = Field(default="", max_length=40)


def is_image(data: bytes, mime: str) -> bool:
    starts = IMAGE_STARTS.get(mime)
    if not starts or not data.startswith(starts):
        return False
    return mime != "image/webp" or data[8:12] == b"WEBP"


def router(
    get_service: Callable[[], TicketService], settings: Settings, plane_transport: httpx.BaseTransport | None = None
) -> APIRouter:
    routes = APIRouter()

    def reply(request: Request, data: dict, code: int = 200) -> JSONResponse:
        return session.with_cors(get_service(), request, JSONResponse(data, status_code=code), METHODS)

    async def who(request: Request) -> str | None:
        # preguntarle a plane lleva un rato: va aparte para no frenar los demás pedidos
        return await run_in_threadpool(session.person, settings, get_service(), request, plane_transport)

    @routes.options("/fondo")
    @routes.options("/fondo/imagen")
    def preflight(request: Request) -> JSONResponse:
        return reply(request, {})

    @routes.get("/fondo")
    async def current(request: Request) -> JSONResponse:
        person = await who(request)
        if person is None:
            return reply(request, {"message": "No pude ver quién sos."}, 401)
        return reply(request, {"background": get_service().store.background(person)})

    @routes.post("/fondo")
    async def change(request: Request) -> JSONResponse:
        try:
            wanted = BackgroundChange.model_validate_json(await request.body())
        except ValidationError:
            return reply(request, {"message": "No entendí qué fondo poner."}, 400)
        pattern = COLOR if wanted.kind == "color" else GRADIENT
        if wanted.kind != "none" and not pattern.fullmatch(wanted.value):
            return reply(
                request, {"message": "Ese fondo no sirve: tiene que ser un color, un degradé o una foto."}, 400
            )
        person = await who(request)
        if person is None:
            return reply(request, {"message": "No pude ver quién sos. Volvé a entrar a Plane y probá de nuevo."}, 401)
        service = get_service()
        if wanted.kind == "none":
            service.store.delete_background(person)
        else:
            service.store.set_background(person, wanted.kind, wanted.value, service.now())
        return reply(request, {"background": service.store.background(person)})

    # la foto va tal cual en el cuerpo, con su tipo en content-type
    @routes.post("/fondo/imagen")
    async def upload(request: Request) -> JSONResponse:
        mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
        data = await request.body()
        if len(data) > MAX_IMAGE_BYTES:
            return reply(request, {"message": "La foto es muy pesada: tiene que pesar menos de 4 MB."}, 413)
        if not is_image(data, mime):
            return reply(request, {"message": "Tiene que ser una foto JPG, PNG o WebP."}, 400)
        person = await who(request)
        if person is None:
            return reply(request, {"message": "No pude ver quién sos. Volvé a entrar a Plane y probá de nuevo."}, 401)
        service = get_service()
        now = service.now()
        # el valor es cuándo se subió, así el navegador no muestra la foto anterior guardada
        service.store.set_background(person, "image", str(int(now.timestamp())), now, data, mime)
        return reply(request, {"background": service.store.background(person)})

    @routes.get("/fondo/imagen")
    async def image(request: Request) -> Response:
        person = await who(request)
        found = get_service().store.background_image(person) if person else None
        if found is None:
            return reply(request, {"message": "No hay foto."}, 404)
        response = session.with_cors(get_service(), request, Response(found[0], media_type=found[1]))
        # es una foto personal: que no la guarde nadie más que el navegador de su dueño
        response.headers["Cache-Control"] = "private, max-age=86400"
        return response

    return routes
