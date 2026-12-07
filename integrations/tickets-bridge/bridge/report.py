# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""resumen semanal: qué entró, qué se resolvió y cuánto tardó de verdad.

para verlo sin esperar al día programado:

    python -m bridge.report             (lo muestra en la terminal)
    python -m bridge.report --publicar  (crea el ticket con el resumen)
"""

from __future__ import annotations

import html
import logging
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING

from .store import Ticket
from .worktime import human_hours, local, work_hours_between

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

LAST_REPORT = "last_report"


def last_slot(service: TicketService) -> datetime:
    """la última vez que tocaba mandar el resumen."""
    settings, now = service.config.weekly_report, local(service.config.work_hours, service.now())
    day = now.date() - timedelta(days=(now.isoweekday() - settings.day) % 7)
    slot = datetime.combine(day, settings.at, now.tzinfo)
    return slot if slot <= now else slot - timedelta(days=7)


def build(service: TicketService, end: datetime) -> tuple[str, list[str]]:
    """título y renglones del resumen de los 7 días anteriores a ``end``."""
    config, start = service.config, end - timedelta(days=7)
    tickets = service.store.tickets()

    def in_week(moment: datetime | None) -> bool:
        return moment is not None and start <= moment < end

    entered = [t for t in tickets if in_week(t.created_at)]
    resolved = [t for t in tickets if in_week(t.completed_at)]
    still_open = [t for t in tickets if not t.closed]
    here = config.work_hours
    title = f"Resumen semanal del {local(here, start):%d/%m} al {local(here, end - timedelta(seconds=1)):%d/%m}"
    lines = [f"Entraron {len(entered)}, se resolvieron {len(resolved)} y quedan {len(still_open)} abiertos."]

    for team in config.teams:
        counts = [sum(t.final_team == team.key for t in group) for group in (entered, resolved, still_open)]
        if any(counts):
            lines.append(f"{team.name}: entraron {counts[0]}, se resolvieron {counts[1]}, quedan {counts[2]}.")

    by_category: dict[str, list[Ticket]] = defaultdict(list)
    hours = {e.key: e.hours for e in config.estimates if e.hours}
    for ticket in resolved:
        if ticket.final_category and ticket.estimate in hours:
            by_category[ticket.final_category].append(ticket)
    for category in config.categories:
        group = by_category.get(category.key)
        if group:
            estimated = median(hours[t.estimate] for t in group)
            real = median(work_hours_between(here, t.started_at or t.created_at, t.completed_at) for t in group)
            lines.append(
                f"{category.label}: se estimó {human_hours(here, estimated)} y tardó {human_hours(here, real)} "
                f"(valor del medio, sobre {len(group)})."
            )

    corrected = Counter(
        (config.team(t.team).name, config.team(t.final_team).name)
        for t in entered
        if t.team != t.final_team and {t.team, t.final_team} <= {team.key for team in config.teams}
    )
    for (before, after), count in corrected.most_common(3):
        lines.append(f"Corregidos a mano de {before} a {after}: {count}.")
    repeated = sum(t.duplicate_of is not None for t in entered)
    if repeated:
        lines.append(f"Posibles repetidos: {repeated}.")
    forgotten = [t for t in still_open if t.reminders]
    if forgotten:
        lines.append("Abiertos que tuvieron alerta: " + ", ".join(service.short_ref(t) for t in forgotten) + ".")
    return title, lines


# resumen semanal: va al chat general y queda como ticket en la columna resúmenes del tablero.
# esa columna cuenta como terminada, así que no suma trabajo pendiente
def publish(service: TicketService, end: datetime) -> None:
    title, lines = build(service, end)
    emails = service.context().user_ids_by_email
    people = [emails[email.lower()] for email in service.config.weekly_report.to if email.lower() in emails]
    items = "".join(f"<li>{html.escape(line)}</li>" for line in lines)
    # si la columna todavía no existe (falta correr el bootstrap), va a la de terminados
    service.create_own_ticket(title, f"<ul>{items}</ul>", people, closed=True, state=service.summary_state())
    service.notifier.send("📊 " + "\n".join([title, *lines]))


def check(service: TicketService) -> bool:
    """publica el resumen si ya tocaba y todavía no salió."""
    if service.config.weekly_report is None:
        return False
    slot = last_slot(service)
    last = service.store.get(LAST_REPORT)
    if last is None:
        # recién instalado: todavía no hay una semana para contar
        service.store.set(LAST_REPORT, slot.isoformat())
        return False
    if datetime.fromisoformat(last) >= slot:
        return False
    publish(service, slot)
    service.store.set(LAST_REPORT, slot.isoformat())
    return True


def main() -> int:
    from .app import build_service
    from .config import Settings

    service = build_service(Settings.from_env())
    end = service.now()
    if "--publicar" in sys.argv[1:]:
        if service.config.weekly_report is None:
            print("Falta el bloque weekly_report en config.yaml", file=sys.stderr)
            return 1
        publish(service, end)
        print("Listo: el resumen está en el proyecto de tickets.")
        return 0
    title, lines = build(service, end)
    print("\n- ".join([title, *lines]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
