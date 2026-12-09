# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""los datos de los widgets que suma el inicio de plane: mis pedidos, sin asignar, con alerta, números de la
semana y cómo se resolvieron los últimos casos."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import dashboard
from .assignment import OPEN_GROUPS
from .worktime import human_hours, work_hours_between

if TYPE_CHECKING:
    from .service import TicketService

MAX_ROWS = 6
SOLVED_ROWS = 4


def _unassigned(service: TicketService) -> list[dict[str, Any]]:
    """los abiertos que nadie tomó, del que más espera al que menos."""
    from .service import OWN_SOURCE

    schedule, now = service.config.work_hours, service.now()
    found = []
    for item in service.plane.list_work_items(service.context().project_id):
        if item.get("external_source") == OWN_SOURCE or item.get("assignees"):
            continue
        if (service.state_group(item) or "backlog") not in OPEN_GROUPS:
            continue
        created = str(item.get("created_at") or "")
        waiting = work_hours_between(schedule, datetime.fromisoformat(created), now) if created else None
        found.append(
            {
                **service.created(item),
                "name": item.get("name", ""),
                "created_at": created,
                "waiting": human_hours(schedule, waiting) if waiting is not None else "",
            }
        )
    found.sort(key=lambda row: row["created_at"])
    return found[:MAX_ROWS]


def _alerts(service: TicketService) -> list[dict[str, Any]]:
    """los abiertos que ya tuvieron recordatorio por llevar mucho tiempo, los más avisados arriba."""
    tickets = [t for t in service.store.tickets() if not t.closed and t.reminders]
    tickets.sort(key=lambda t: (-t.reminders, t.created_at))
    return [{**service.similar_summary(t), "reminders": t.reminders} for t in tickets[:MAX_ROWS]]


def _numbers(service: TicketService) -> dict[str, Any] | None:
    # solo totales de esta semana, igual que la pantalla de números
    if service.config.dashboard is None:
        return None
    numbers = dashboard.build(service, 1)
    return {
        "entered": numbers.entered,
        "resolved": numbers.resolved,
        "still_open": numbers.still_open,
        "usual_time": numbers.usual_time,
        "first_response": numbers.first_response,
        "satisfied": numbers.satisfied,
    }


def build(service: TicketService, person: str | None) -> dict[str, Any]:
    requests = []
    if person and person in service.context().people:
        requests = [
            {key: request[key] for key in ("ref", "url", "name", "status", "open", "assignees", "joined")}
            for request in service.requests_of(person)[:MAX_ROWS]
        ]
    return {
        "form": service.config.form is not None,
        "requests": requests,
        "unassigned": _unassigned(service),
        "alerts": _alerts(service),
        "numbers": _numbers(service),
        "solved": [
            {**service.similar_summary(t), "how": t.resolution or ""}
            for t in service.solved_with_resolution()[:SOLVED_ROWS]
        ],
    }


def allowed_origin(service: TicketService, origin: str | None) -> str | None:
    """solo el inicio de plane puede leer esto desde el navegador: se compara el nombre de la máquina."""
    if not origin or not service.plane_web_url:
        return None
    return origin if urlsplit(origin).hostname == urlsplit(service.plane_web_url).hostname else None


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()

    # lo pide el inicio de plane (los widgets de apps/web/components/home/tienda-negocio). no pide contraseña,
    # como mis pedidos y ayuda: es para la red de la oficina
    @routes.get("/inicio")
    def home(request: Request, persona: str | None = None) -> JSONResponse:
        service = get_service()
        response = JSONResponse(build(service, persona or None))
        origin = allowed_origin(service, request.headers.get("origin"))
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        return response

    return routes
