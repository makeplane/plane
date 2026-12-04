# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""tickets que se crean solos y la pantalla de números."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from bridge import dashboard, recurring
from bridge.app import create_app
from bridge.config import Absence, RecurringTicket, Settings
from bridge.worktime import local

from .test_bridge import created_event
from .test_features import Office, at


@pytest.fixture
def office(config, plane, client) -> Office:
    return Office(config, plane, client)


def run(office: Office, day: int, hour: int) -> list[dict]:
    """los tickets nuevos de esa revisión."""
    office.clock = at(day, hour)
    items = office.plane.items[office.project_id]
    before = len(items)
    recurring.check(office.service, list(items))
    return items[before:]


# -- tickets que se repiten -----------------------------------------------------------


def test_weekly_ticket(office):
    member = office.config.teams[2].members[0]
    stock = {"name": "stock", "title": "Revisar el stock", "details": "a < b", "weekdays": [1], "priority": "high"}
    office.config.recurring = [RecurringTicket(**stock, team=office.config.teams[2].key, assignee=member.email)]
    assert run(office, 7, 10) == []  # recién configurado: empieza la semana que viene
    assert run(office, 14, 8) == []
    (item,) = run(office, 14, 9)
    assert (item["name"], item["priority"], item["external_id"]) == ("Revisar el stock", "high", "stock-2026-12-14")
    assert office.email(item) == member.email and "a &lt; b" in item["description_html"]
    assert run(office, 14, 10) == []

    # se clasifica como cualquiera, pero respeta el equipo, y al cerrarlo no le avisa a nadie
    assert office.service.handle_event(created_event(item)) == "triaged"
    assert "Equipo: Marketing" in office.labels(item)
    assert run(office, 21, 9) == []  # el anterior sigue abierto
    assert office.move(item, "completed") == "ignored"

    member.away = [Absence(start=date(2026, 12, 28), end=date(2026, 12, 31))]
    (item,) = run(office, 30, 9)  # el servicio estuvo apagado el lunes
    assert item["external_id"] == "stock-2026-12-28" and item["assignees"] == []


def test_month_days(office):
    def last(day: int, month_day: int) -> date:
        ticket = RecurringTicket(name="x", title="x", month_day=month_day)
        return recurring.last_slot(ticket, local(office.config.work_hours, at(day, 12))).date()

    assert last(15, 20) == date(2026, 11, 20)
    assert last(15, 31) == date(2026, 11, 30)
    assert last(31, 31) == date(2026, 12, 31)


@pytest.mark.parametrize("days", [{}, {"weekdays": [1], "month_day": 1}, {"weekdays": [8]}, {"week_days": [1]}])
def test_recurring_needs_valid_days(days):
    with pytest.raises(ValidationError):
        RecurringTicket(name="x", title="x", **days)


# -- pantalla de números --------------------------------------------------------------


def test_numbers(office):
    office.clock = at(1, 10)
    old = office.ticket("El checkout no funciona, cliente Gómez")
    office.clock = at(1, 14)
    office.move(old, "completed")
    office.clock = at(8, 10)
    office.ticket("No anda el checkout, cliente <b>Pérez</b>")
    office.ticket("Hacer un banner")
    numbers = dashboard.build(office.service, 4)
    assert (numbers.entered, numbers.resolved, numbers.still_open, numbers.usual_time) == (3, 1, 2, "4 horas")
    weeks = [(week.start.day, week.entered, week.resolved) for week in numbers.weeks]
    assert weeks == [(16, 0, 0), (23, 0, 0), (30, 1, 1), (7, 2, 0)]
    assert [(t.entered, t.resolved, t.still_open) for t in numbers.teams] == [(2, 1, 1), (0, 0, 0), (1, 0, 1)]
    assert ("checkout", 2) in numbers.topics and "cliente" not in dict(numbers.topics)
    assert ("Error", 2) in numbers.categories


def test_numbers_page(office):
    settings = Settings(plane_base_url="http://p", plane_api_key="k")
    web = TestClient(create_app(service=office.service, settings=settings))
    assert "Todavía no hay tickets en estas semanas" in web.get("/numeros").text
    office.ticket("No anda el checkout, cliente Pérez")
    page = web.get("/numeros?semanas=12").text
    # solo totales: ni títulos ni personas
    assert "{{" not in page and "Pérez" not in page and "@" not in page.partition("</style>")[2]
    assert page.count('class="semana"') == 12
    assert web.get("/numeros?semanas=9999").status_code == 422
    office.config.dashboard = None
    assert web.get("/numeros").status_code == 404


def test_axis_uses_round_numbers():
    assert [dashboard.axis_step(n) for n in (1, 4, 5, 9, 21, 90)] == [1, 1, 2, 5, 10, 50]
