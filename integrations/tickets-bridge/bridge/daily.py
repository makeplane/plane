# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""resumen de cada mañana: a cada persona, sus tickets abiertos en el orden en que conviene hacerlos.

para verlo sin esperar a la hora programada:

    python -m bridge.daily           (lo muestra en la terminal)
    python -m bridge.daily --enviar  (se lo manda a cada persona)
"""

from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from .assignment import OPEN_GROUPS, ref_id
from .config import WAITING_LABEL
from .triage import PRIORITY_ORDER
from .worktime import local

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

LAST_DAILY = "last_daily"
# si el servicio estuvo apagado a la mañana, más tarde que esto ya no tiene sentido
LATE = timedelta(hours=3)
MAX_TICKETS = 10


def _order(item: dict[str, Any]) -> tuple[int, str, str]:
    """primero la prioridad, después lo que vence antes y después lo más viejo."""
    priority = PRIORITY_ORDER.get(item.get("priority") or "none", 0)
    return -priority, item.get("target_date") or "9999", item.get("created_at") or ""


def _line(service: TicketService, item: dict[str, Any], today: date) -> str:
    from .service import PRIORITY_LABELS

    notes = [PRIORITY_LABELS[item.get("priority") or "none"]]
    if service.state_group(item) == "started":
        notes.append("en curso")
    if service.has_alert(item, WAITING_LABEL):
        notes.append("⏳ esperando al cliente")
    if item.get("target_date"):
        due = date.fromisoformat(item["target_date"])
        notes.append("vencido" if due < today else "vence hoy" if due == today else f"vence el {due:%d/%m}")
    return f"{service.ticket_ref(item)} {item.get('name', '')}\n   {' · '.join(notes)}"


# tus tickets de hoy: cada mañana, a cada uno por telegram, sus abiertos y por cuál empezar.
# los que esperan al cliente van al final
def build(service: TicketService, items: list[dict[str, Any]], person: str) -> str | None:
    """el mensaje para una persona (id), o nada si no tiene tickets abiertos."""
    mine = [
        item
        for item in items
        if person in map(ref_id, item.get("assignees") or []) and service.state_group(item) in OPEN_GROUPS
    ]
    if not mine:
        return None
    today = local(service.config.work_hours, service.now()).date()
    # los que esperan una respuesta de afuera van al final: hoy no se puede avanzar con esos
    ordered = sorted(mine, key=lambda item: (service.has_alert(item, WAITING_LABEL), *_order(item)))
    first, *others = [_line(service, item, today) for item in ordered]
    count = "1 ticket abierto" if len(mine) == 1 else f"{len(mine)} tickets abiertos"
    text = f"☀️ Buen día, {service.name_of(person)}. Tenés {count}.\n\n👉 Empezá por este:\n{first}"
    if others:
        shown = others[: MAX_TICKETS - 1]
        text += "\n\nDespués:\n" + "\n".join(shown)
        if len(others) > len(shown):
            text += f"\ny {len(others) - len(shown)} más, en Plane."
    return text


def messages(service: TicketService, items: list[dict[str, Any]]) -> dict[str, str]:
    """el mensaje de cada persona (id) que conectó su telegram y hoy trabaja."""
    today = local(service.config.work_hours, service.now()).date()
    away = {m.email.lower() for team in service.config.teams for m in team.members if service.is_away(m, today)}
    emails = service.context().user_ids_by_email
    people = set(service.private_chats()) - {emails.get(email) for email in away}
    found = {person: build(service, items, person) for person in sorted(people)}
    return {person: text for person, text in found.items() if text}


def send(service: TicketService, items: list[dict[str, Any]]) -> int:
    ready = messages(service, items)
    for person, text in ready.items():
        service.notify([person], text, only_private=True)
    return len(ready)


def check(service: TicketService, items: list[dict[str, Any]]) -> bool:
    """manda el resumen si ya es la hora y hoy todavía no salió."""
    settings, schedule = service.config.daily_summary, service.config.work_hours
    if settings is None:
        return False
    now = local(schedule, service.now())
    slot = datetime.combine(now.date(), settings.at, now.tzinfo)
    if now.isoweekday() not in schedule.days or not slot <= now < slot + LATE:
        return False
    if service.store.get(LAST_DAILY) == now.date().isoformat():
        return False
    # se anota antes: si algo falla a la mitad, mejor que falte uno a que se repitan cada 5 minutos
    service.store.set(LAST_DAILY, now.date().isoformat())
    logger.info("Daily summary sent to %s people", send(service, items))
    return True


def main() -> int:
    from .app import build_service
    from .config import Settings

    service = build_service(Settings.from_env())
    items = service.plane.list_work_items(service.context().project_id)
    if "--enviar" in sys.argv[1:]:
        print(f"Resúmenes enviados: {send(service, items)}")
        return 0
    print("\n\n".join(messages(service, items).values()) or "Nadie con Telegram conectado tiene tickets abiertos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
