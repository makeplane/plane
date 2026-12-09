# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""lo que el tablero de plane le suma a cada tarjeta: cuánto le queda para el límite de su prioridad y si
lleva días sin moverse. lo lee apps/web/components/tienda-negocio/board-times.tsx."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .assignment import OPEN_GROUPS
from .config import WAITING_LABEL
from .home import allowed_origin
from .worktime import hours_per_day, human_hours, work_hours_between

if TYPE_CHECKING:
    from .config import Board, WorkHours
    from .service import TicketService

# todas las pestañas abiertas del tablero piden esto cada minuto: así plane recibe una sola consulta
CACHE_SECONDS = 30

Level = Literal["ok", "soon", "late"]


def limit_of(board: Board, schedule: WorkHours, priority: str, used: float) -> dict[str, str] | None:
    """el límite de un ticket que ya lleva ``used`` horas laborales abierto."""
    limit = board.limits.get(priority)  # type: ignore[call-overload]
    if limit is None:
        return None
    left = limit - used
    level: Level = "late" if left <= 0 else "soon" if left <= limit * board.soon else "ok"
    text = f"Vencido hace {human_hours(schedule, -left)}" if left <= 0 else f"Quedan {human_hours(schedule, left)}"
    return {"level": level, "text": text}


def build(service: TicketService) -> dict[str, Any]:
    from .service import OWN_SOURCE

    board, schedule, now = service.config.board, service.config.work_hours, service.now()
    if board is None:
        return {"tickets": {}}
    tickets: dict[str, dict[str, Any]] = {}
    for item in service.plane.list_work_items(service.context().project_id):
        if item.get("external_source") == OWN_SOURCE:
            continue
        if (service.state_group(item) or "backlog") not in OPEN_GROUPS:
            continue
        # esperando una respuesta de afuera: no corre el reloj de nadie de la oficina
        if service.has_alert(item, WAITING_LABEL):
            continue
        entry: dict[str, Any] = {}
        created = str(item.get("created_at") or "")
        if created:
            used = work_hours_between(schedule, datetime.fromisoformat(created), now)
            limit = limit_of(board, schedule, str(item.get("priority") or "none"), used)
            if limit:
                entry["limit"] = limit
        updated = str(item.get("updated_at") or created)
        if board.still_after and updated:
            still = work_hours_between(schedule, datetime.fromisoformat(updated), now)
            if still >= board.still_after * hours_per_day(schedule):
                entry["still"] = f"Sin cambios hace {human_hours(schedule, still)}"
        if entry:
            tickets[str(item["id"])] = entry
    return {"tickets": tickets}


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()
    cache: dict[str, Any] = {"at": float("-inf"), "data": None}

    # sin contraseña, como /inicio: es para la red de la oficina y solo lo lee plane
    @routes.get("/tablero")
    def tickets(request: Request) -> JSONResponse:
        service = get_service()
        if time.monotonic() - cache["at"] > CACHE_SECONDS:
            cache["data"], cache["at"] = build(service), time.monotonic()
        response = JSONResponse(cache["data"])
        origin = allowed_origin(service, request.headers.get("origin"))
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        return response

    return routes
