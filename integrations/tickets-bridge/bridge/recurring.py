# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""tickets que se crean solos cada semana o cada mes, según ``recurring`` en config.yaml."""

from __future__ import annotations

import calendar
import logging
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from .assignment import OPEN_GROUPS
from .config import RecurringTicket
from .plane_client import PlaneError
from .worktime import local

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)


def _is_day(ticket: RecurringTicket, day: date) -> bool:
    if ticket.month_day is None:
        return day.isoweekday() in ticket.weekdays
    return day.day == min(ticket.month_day, calendar.monthrange(day.year, day.month)[1])


def last_slot(ticket: RecurringTicket, now: datetime) -> datetime:
    """la última vez que tocaba crearlo."""
    # 32 días alcanzan para encontrar el del mes pasado
    for days in range(33):
        day = now.date() - timedelta(days=days)
        slot = datetime.combine(day, ticket.at, now.tzinfo)
        if slot <= now and _is_day(ticket, day):
            return slot
    raise ValueError(f"recurring '{ticket.name}' has no days")


def _still_open(service: TicketService, ticket: RecurringTicket, items: list[dict[str, Any]]) -> bool:
    from .service import RECURRING_SOURCE

    return any(
        item.get("external_source") == RECURRING_SOURCE
        # el id es el nombre y la fecha: stock-2026-12-07
        and str(item.get("external_id"))[:-11] == ticket.name
        and service.state_group(item) in OPEN_GROUPS
        for item in items
    )


def _create(service: TicketService, ticket: RecurringTicket, day: date) -> None:
    from .service import RECURRING_SOURCE, paragraphs

    ctx = service.context()
    payload: dict[str, Any] = {
        "name": ticket.title,
        "description_html": paragraphs(ticket.details) or "<p></p>",
        "external_source": RECURRING_SOURCE,
        "external_id": f"{ticket.name}-{day.isoformat()}",
    }
    if ticket.priority:
        payload["priority"] = ticket.priority
    if ticket.team:
        # con la etiqueta puesta, al clasificarlo se respeta el equipo
        label = ctx.label_ids.get(service.config.team(ticket.team).label.lower())
        payload["labels"] = [label] if label else []
    email = (ticket.assignee or "").lower()
    members = [m for team in service.config.teams for m in team.members if m.email.lower() == email]
    if email in ctx.user_ids_by_email and not any(service.is_away(member, day) for member in members):
        payload["assignees"] = [ctx.user_ids_by_email[email]]
    try:
        service.plane.create_work_item(ctx.project_id, payload)
    except PlaneError as exc:
        # 409: ya se había creado el de ese día
        if exc.status_code != 409:
            raise


# tickets que se repiten cada semana o cada mes. si el anterior sigue abierto, no crea otro
def check(service: TicketService, items: list[dict[str, Any]]) -> int:
    """crea los que tocan. si el servicio estuvo apagado, crea uno solo y no todos los que faltaron."""
    created = 0
    now = local(service.config.work_hours, service.now())
    for ticket in service.config.recurring:
        key, slot = f"recurring:{ticket.name}", last_slot(ticket, now)
        last = service.store.get(key)
        if last is not None and datetime.fromisoformat(last) < slot:
            if _still_open(service, ticket, items):
                logger.info("Recurring ticket '%s' skipped: the previous one is still open", ticket.name)
            else:
                _create(service, ticket, slot.date())
                created += 1
        # recién agregado a la config: empieza en la próxima fecha
        service.store.set(key, slot.isoformat())
    return created
