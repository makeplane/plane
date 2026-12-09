# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""pantalla con los números de los tickets. muestra solo totales: la puede ver cualquiera en la oficina."""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from . import layout
from .keywords import find_keywords, normalize
from .similarity import COMMON_WORDS
from .store import Feedback, Ticket
from .worktime import human_hours, local, work_hours_between

if TYPE_CHECKING:
    from .service import TicketService

PAGE = Path(__file__).with_name("dashboard.html")
MAX_ROWS = 8


@dataclass
class Week:
    start: date
    entered: int
    resolved: int


@dataclass
class TeamRow:
    name: str
    entered: int
    resolved: int
    still_open: int
    usual_time: str
    first_response: str
    satisfied: str


@dataclass
class Numbers:
    entered: int
    resolved: int
    still_open: int
    usual_time: str
    first_response: str
    satisfied: str
    weeks: list[Week]
    teams: list[TeamRow]
    categories: list[tuple[str, int]]
    topics: list[tuple[str, int]]


def _topics(service: TicketService, tickets: list[Ticket]) -> list[tuple[str, int]]:
    """las palabras de las reglas que más aparecen. salen de la config, así que no muestran datos de clientes."""
    # las que solo dicen el tipo o la prioridad ("no anda", "urgente") no son un tema, ni las que están en todos
    keywords = {normalize(k): k for rule in service.config.rules if rule.team or rule.skills for k in rule.keywords}
    for word in COMMON_WORDS:
        keywords.pop(word, None)
    counts = Counter(keyword for ticket in tickets for keyword in find_keywords(ticket.text, keywords.values()))
    return [(keyword, count) for keyword, count in counts.most_common(MAX_ROWS) if count > 1]


def satisfied(answers: list[Feedback]) -> str:
    """cuántos de quienes contestaron dijeron que quedó bien."""
    good = sum(1 for answer in answers if answer.good)
    return f"{good} de {len(answers)}" if answers else "—"


def build(service: TicketService, weeks: int) -> Numbers:
    """los números de las últimas semanas, contando la actual. las semanas empiezan el lunes."""
    schedule, tickets = service.config.work_hours, service.store.tickets()
    now = local(schedule, service.now())
    this_week = now.date() - timedelta(days=now.weekday())
    starts = [this_week - timedelta(weeks=back) for back in reversed(range(weeks))]
    since = datetime.combine(starts[0], time(), now.tzinfo)

    def week_of(moment: datetime) -> date:
        day = local(schedule, moment).date()
        return day - timedelta(days=day.weekday())

    def usual_time(group: list[Ticket]) -> str:
        hours = [work_hours_between(schedule, t.created_at, t.completed_at) for t in group if t.completed_at]
        return human_hours(schedule, median(hours)) if hours else "—"

    def first_response(group: list[Ticket]) -> str:
        # cuánto se tardó en contestarle a quien lo pidió, en horas de trabajo
        hours = [work_hours_between(schedule, t.created_at, t.first_response_at) for t in group if t.first_response_at]
        return human_hours(schedule, median(hours)) if hours else "—"

    entered = [t for t in tickets if t.created_at >= since]
    resolved = [t for t in tickets if t.completed_at and t.completed_at >= since]
    still_open = [t for t in tickets if not t.closed]
    answers = [
        f for f in service.store.all_feedback() if f.good is not None and f.answered_at and f.answered_at >= since
    ]
    team_of = {t.id: t.final_team for t in tickets}
    came, done = (
        Counter(map(week_of, m)) for m in ([t.created_at for t in entered], [t.completed_at for t in resolved])
    )
    teams = []
    for team in service.config.teams:
        mine = [[t for t in group if t.final_team == team.key] for group in (entered, resolved, still_open)]
        answered = [f for f in answers if team_of.get(f.ticket_id) == team.key]
        teams.append(
            TeamRow(team.name, *map(len, mine), usual_time(mine[1]), first_response(mine[0]), satisfied(answered))
        )
    labels = {
        category.key: category.label.partition(": ")[2] or category.label for category in service.config.categories
    }
    categories = Counter(labels[t.final_category] for t in entered if t.final_category in labels)
    return Numbers(
        entered=len(entered),
        resolved=len(resolved),
        still_open=len(still_open),
        usual_time=usual_time(resolved),
        first_response=first_response(entered),
        satisfied=satisfied(answers),
        weeks=[Week(start, came[start], done[start]) for start in starts],
        teams=teams,
        categories=categories.most_common(MAX_ROWS),
        topics=_topics(service, entered),
    )


def axis_step(largest: int) -> int:
    """cada cuánto va una línea, para que sean números redondos y como mucho cuatro."""
    scale = 1
    while True:
        for base in (1, 2, 5):
            if base * scale * 4 >= largest:
                return base * scale
        scale *= 10


def _bars(rows: list[tuple[str, int]], empty: str) -> str:
    if not rows:
        return f'<p class="vacio">{empty}</p>'
    largest = max(count for _, count in rows)
    items = "".join(
        f'<li><span>{html.escape(name)}</span><span class="pista"><i style="width:{count / largest * 100:.1f}%"></i>'
        f"<b>{count}</b></span></li>"
        for name, count in rows
    )
    return f'<ul class="barras">{items}</ul>'


def _weeks_chart(weeks: list[Week]) -> str:
    largest = max(max(week.entered, week.resolved) for week in weeks)
    if not largest:
        return '<p class="vacio">Todavía no hay tickets en estas semanas.</p>'
    step = axis_step(largest)
    top = -(-largest // step) * step
    lines = "".join(
        f'<span class="linea" style="bottom:{value / top * 100:.1f}%"><small>{value}</small></span>'
        for value in range(0, top + 1, step)
    )
    # con muchas semanas no entran todas las fechas
    every = 1 if len(weeks) <= 4 else 3
    columns = "".join(
        f'<div class="semana" tabindex="0" role="img" '
        f'aria-label="Semana del {week.start:%d/%m}: entraron {week.entered}, se resolvieron {week.resolved}">'
        f'<i class="entraron" style="height:{week.entered / top * 100:.1f}%"></i>'
        f'<i class="resueltos" style="height:{week.resolved / top * 100:.1f}%"></i>'
        f"{f'<small>{week.start:%d/%m}</small>' if (len(weeks) - 1 - number) % every == 0 else ''}"
        f'<span class="globo">Semana del {week.start:%d/%m}<br><b>{week.entered}</b> entraron<br>'
        f"<b>{week.resolved}</b> resueltos</span></div>"
        for number, week in enumerate(weeks)
    )
    rows = "".join(f"<tr><th>{w.start:%d/%m}</th><td>{w.entered}</td><td>{w.resolved}</td></tr>" for w in weeks)
    return (
        '<p class="leyenda"><span><i class="entraron"></i>Entraron</span><span><i class="resueltos"></i>Resueltos</span></p>'
        f'<div class="grafico">{lines}<div class="semanas">{columns}</div></div>'
        "<details><summary>Ver como tabla</summary><table><thead><tr><th>Semana del</th><th>Entraron</th>"
        f"<th>Resueltos</th></tr></thead><tbody>{rows}</tbody></table></details>"
    )


def render(title: str, numbers: Numbers, weeks: int) -> str:
    tiles = [
        ("Entraron", numbers.entered),
        ("Resueltos", numbers.resolved),
        ("Abiertos ahora", numbers.still_open),
        ("Tiempo habitual", numbers.usual_time),
        ("Primera respuesta", numbers.first_response),
        ("Quedaron conformes", numbers.satisfied),
    ]
    teams = "".join(
        f"<tr><th>{html.escape(t.name)}</th><td>{t.entered}</td><td>{t.resolved}</td><td>{t.still_open}</td>"
        f"<td>{t.usual_time}</td><td>{t.first_response}</td><td>{t.satisfied}</td></tr>"
        for t in numbers.teams
    )
    values = {
        "title": html.escape(title),
        "periods": "".join(
            f'<a href="?semanas={option}"{" aria-current=page" if option == weeks else ""}>{option} semanas</a>'
            for option in (4, 12)
        ),
        "tiles": "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in tiles),
        "weeks": _weeks_chart(numbers.weeks),
        "teams": teams,
        "categories": _bars(numbers.categories, "Todavía no hay tickets con tipo."),
        "topics": _bars(numbers.topics, "Nada se repitió todavía."),
    }
    page = PAGE.read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace(f"{{{{{key}}}}}", value)
    return page


def router(get_service: Callable[[], TicketService]) -> APIRouter:
    routes = APIRouter()

    # totales por semana, área, tipo y tema. no muestra nombres ni títulos porque no pide contraseña
    @routes.get("/numeros", response_class=HTMLResponse)
    def show(semanas: Literal["4", "12"] = "4") -> str:
        service = get_service()
        if service.config.dashboard is None:
            raise HTTPException(status_code=404)
        page = render(service.config.dashboard.title, build(service, int(semanas)), int(semanas))
        return layout.fill(page, service, "/numeros")

    return routes
