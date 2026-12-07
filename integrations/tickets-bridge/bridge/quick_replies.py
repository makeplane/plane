# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""las respuestas rápidas de config.yaml, para el cuadro de comentarios de plane."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from fastapi import APIRouter, Response

if TYPE_CHECKING:
    from .service import TicketService


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()

    # plane pide acá las respuestas rápidas para el botón de los comentarios
    @routes.get("/respuestas")
    def replies(response: Response) -> dict[str, list[dict[str, str]]]:
        # la pide la página de plane, que está en otro puerto. son textos de la oficina, sin datos de nadie
        response.headers["Access-Control-Allow-Origin"] = "*"
        # si se cambia config.yaml, que se vea al reiniciar sin esperar
        response.headers["Cache-Control"] = "no-store"
        return {"replies": [reply.model_dump() for reply in get_service().config.quick_replies]}

    return routes
