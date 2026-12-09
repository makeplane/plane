# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""quién está usando la página de plane, para lo que la web le pide a este servicio en nombre de alguien.

el navegador manda la cookie de la sesión de plane también a este puerto (las cookies no distinguen puertos), así
que se le pregunta a plane de quién es. lo usan el botón "pedir solución", las portadas de las tarjetas y el fondo de cada persona.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, TypeVar

import httpx
from fastapi import Request, Response

from .config import Settings
from .home import allowed_origin

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger("bridge.session")

R = TypeVar("R", bound=Response)

# la cookie con la que plane sabe quién está adentro
SESSION_COOKIE = "session-id"


def person(
    settings: Settings,
    service: TicketService,
    request: Request,
    transport: httpx.BaseTransport | None = None,
) -> str | None:
    """el id de quien hace el pedido, si viene de la página de plane y es del proyecto. si no, None."""
    # solo desde la página de plane: así otra página no puede pedir cosas en nombre de alguien
    if allowed_origin(service, request.headers.get("origin")) is None:
        return None
    session = request.cookies.get(SESSION_COOKIE)
    if not session:
        return None
    try:
        with httpx.Client(transport=transport, timeout=10.0) as http:
            response = http.get(
                f"{settings.plane_base_url}/api/users/me/", headers={"Cookie": f"{SESSION_COOKIE}={session}"}
            )
    except httpx.HTTPError:
        logger.warning("Could not ask Plane who is using the page")
        return None
    if response.status_code != 200:
        return None
    found = str(response.json().get("id") or "")
    return found if found in service.context().people else None


def with_cors(service: TicketService, request: Request, response: R, methods: str = "") -> R:
    """deja leer la respuesta a la página de plane, que está en otro puerto y manda la cookie de la sesión."""
    origin = allowed_origin(service, request.headers.get("origin"))
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
        if methods:
            response.headers["Access-Control-Allow-Methods"] = methods
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Cache-Control"] = "no-store"
    return response
