# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""avisa de los tickets que nadie empezó, y de los que hace mucho esperan una respuesta del cliente."""

from __future__ import annotations

import html
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

from .assignment import OPEN_GROUPS, ref_id
from .config import FORGOTTEN_LABEL, WAITING_LABEL
from .store import Ticket
from .telegram import ticket_buttons
from .worktime import human_hours, is_working, local, work_hours_between

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)


# tickets olvidados: si nadie lo empieza en las horas de trabajo que marca su prioridad, pone sin atender
# y avisa al responsable. si sigue igual, avisa a todo el equipo
def check(service: TicketService, items: list[dict[str, Any]]) -> int:
    """revisa los tickets abiertos y devuelve cuántos avisos mandó."""
    config, now = service.config, service.now()
    if not config.reminders or not is_working(config.work_hours, now):
        return 0
    sent = 0
    for item in items:
        ticket = service.store.ticket(str(item["id"]))
        steps = config.reminders.get(item.get("priority") or "none")
        if ticket is None or steps is None or ticket.started_at or ticket.closed:
            continue
        # se está esperando una respuesta de afuera: no es que se olvidaron
        if service.has_alert(item, WAITING_LABEL):
            continue
        waited = work_hours_between(config.work_hours, ticket.created_at, now)
        level = 2 if steps.again is not None and waited >= steps.again else 1 if waited >= steps.first else 0
        if level <= ticket.reminders:
            continue
        _send(service, item, ticket, level, waited, now)
        service.store.update_ticket(ticket.id, reminders=level)
        sent += 1
    return sent


def _send(
    service: TicketService, item: dict[str, Any], ticket: Ticket, level: int, waited: float, now: datetime
) -> None:
    from .service import PRIORITY_LABELS

    ctx, config = service.context(), service.config
    waiting = human_hours(config.work_hours, waited)
    priority = PRIORITY_LABELS[item.get("priority") or "none"].lower()
    service.comment(
        ticket.id,
        f"<p>⏰ Este ticket de prioridad {priority} lleva {waiting} de trabajo sin que nadie lo empiece. "
        "Si ya lo estás viendo, pasalo a un estado en curso.</p>",
    )
    # la etiqueta es lo que hace que plane le avise al responsable
    service.add_alert(item, FORGOTTEN_LABEL)
    if level == 2 or not item.get("assignees"):
        today = local(config.work_hours, now).date()
        team = config.team(ticket.final_team)
        emails = [member.email.lower() for member in team.members if not service.is_away(member, today)]
        service.create_own_ticket(
            f"⏰ {service.short_ref(ticket)} necesita que alguien de {team.name} lo tome",
            f"<p>{service.link(ticket)}: {html.escape(ticket.name)}</p><p>Es de prioridad {priority} y lleva {waiting} "
            "de trabajo sin que nadie lo empiece. El que lo toma se lo asigna y lo pasa a un estado en curso.</p>",
            [ctx.user_ids_by_email[email] for email in emails if email in ctx.user_ids_by_email],
            closed=True,
        )
    service.notify(
        [ref_id(assignee) for assignee in item.get("assignees") or []],
        f"⏰ Sin empezar hace {waiting}: {service.ticket_ref(item)} {item.get('name', '')}",
        ticket_buttons(ticket.id),
    )
    logger.info("Reminder %s for %s", level, ticket.id)


def _waiting_keys(item_id: str) -> tuple[str, str]:
    return f"waiting_since:{item_id}", f"waiting_reminded:{item_id}"


# esperando al cliente: con esa etiqueta no hay alertas de olvidado. pasadas remind_after horas de trabajo
# (16 por defecto) le recuerda una sola vez al responsable
def check_waiting(service: TicketService, items: list[dict[str, Any]]) -> int:
    """si un ticket lleva mucho "Esperando al cliente", le recuerda al responsable que vuelva a escribirle.

    cuenta desde que el servicio vio la etiqueta. avisa una vez por espera: si la sacan y la vuelven a poner,
    empieza de nuevo.
    """
    config, now = service.config, service.now()
    if config.waiting is None:
        return 0
    sent = 0
    for item in items:
        since_key, reminded_key = _waiting_keys(str(item["id"]))
        if not service.has_alert(item, WAITING_LABEL) or service.state_group(item) not in OPEN_GROUPS:
            if service.store.get(since_key):
                service.store.delete(since_key)
                service.store.delete(reminded_key)
            continue
        since = service.store.get(since_key)
        if since is None:
            service.store.set(since_key, now.isoformat())
            continue
        waited = work_hours_between(config.work_hours, datetime.fromisoformat(since), now)
        if (
            waited < config.waiting.remind_after
            or service.store.get(reminded_key)
            or not is_working(config.work_hours, now)
        ):
            continue
        waiting = human_hours(config.work_hours, waited)
        service.comment(
            str(item["id"]),
            f"<p>⏳ Hace {waiting} de trabajo que este ticket espera una respuesta del cliente. "
            "¿Le escribiste de nuevo? Si ya no hace falta esperar, sacale la etiqueta "
            f"{html.escape(WAITING_LABEL.label)}.</p>",
        )
        service.notify(
            [ref_id(assignee) for assignee in item.get("assignees") or []],
            f"⏳ Esperando al cliente hace {waiting}: {service.ticket_ref(item)} {item.get('name', '')}\n"
            "¿Le escribiste de nuevo?",
        )
        service.store.set(reminded_key, now.isoformat())
        sent += 1
    return sent
