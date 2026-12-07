# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la etiqueta "Esperando al cliente": frena las alertas, recuerda volver a escribir y se va con la respuesta."""

from __future__ import annotations

import pytest

from bridge import daily, jobs, reminders
from bridge.config import WAITING_LABEL

from .test_features import Office, at


@pytest.fixture
def office(config, plane, client) -> Office:
    return Office(config, plane, client)


def dev(office: Office, number: int) -> str:
    return office.plane.member_id(f"dev{number}@tiendanegocio.com")


def wait_for_client(office: Office, item: dict) -> None:
    """le pone la etiqueta a mano, como haría alguien en plane."""
    label_id = next(
        label["id"] for label in office.plane.labels[office.project_id] if label["name"] == WAITING_LABEL.label
    )
    item["labels"] = [*item["labels"], label_id]
    office.update(item, "label_ids")


def comment(office: Office, item: dict, author: str) -> str:
    data = {
        "project": office.project_id,
        "issue": item["id"],
        "actor": author,
        "comment_html": "<p>Ya les pasé el dato</p>",
    }
    return office.service.handle_event({"event": "issue_comment", "action": "created", "data": data})


def waiting_reminders(office: Office, item: dict) -> list[str]:
    return [comment for comment in office.comments(item) if comment.startswith("<p>⏳")]


def test_the_label_exists_only_when_turned_on(config, plane, client):
    config.waiting = None
    assert WAITING_LABEL not in config.alert_labels
    office = Office(config, plane, client)
    assert WAITING_LABEL.label not in {label["name"] for label in plane.labels[office.project_id]}


def test_waiting_tickets_get_no_forgotten_alerts(office):
    # urgente: sin la etiqueta avisaría a las 2 horas
    item = office.ticket("El checkout no funciona al cliente 5, adjunto captura", assignees=[dev(office, 1)])
    wait_for_client(office, item)
    before = len(office.comments(item))
    office.clock = at(7, 15)
    jobs.tick(office.service)
    assert len(office.comments(item)) == before
    assert "Sin atender" not in office.labels(item) and office.own_tickets() == []


def test_one_reminder_after_two_working_days(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    wait_for_client(office, item)
    jobs.tick(office.service)  # empieza a contar acá: lunes 10 hs

    office.clock = at(8, 16)  # 15 horas de trabajo
    jobs.tick(office.service)
    assert waiting_reminders(office, item) == []

    office.clock = at(8, 17)  # 16 horas
    jobs.tick(office.service)
    jobs.tick(office.service)  # no repite
    (reminder,) = waiting_reminders(office, item)
    assert "¿Le escribiste de nuevo?" in reminder and "Esperando al cliente" in reminder
    assert office.notifier.messages[-1].startswith("⏳ Esperando al cliente hace ")
    assert "TCK-1 (http://plane.local/tienda/browse/TCK-1/) Cambiar el dominio" in office.notifier.messages[-1]

    office.clock = at(10, 17)
    jobs.tick(office.service)
    assert len(waiting_reminders(office, item)) == 1


def test_no_reminder_out_of_hours_or_when_turned_off(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    wait_for_client(office, item)
    jobs.tick(office.service)
    office.clock = at(8, 22)  # ya pasaron las horas, pero es de noche
    assert reminders.check_waiting(office.service, office.plane.items[office.project_id]) == 0
    office.config.waiting = None
    office.clock = at(9, 12)
    assert reminders.check_waiting(office.service, office.plane.items[office.project_id]) == 0


def test_the_wait_starts_again_if_the_label_comes_back(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    wait_for_client(office, item)
    jobs.tick(office.service)
    office.clock = at(8, 17)
    jobs.tick(office.service)
    assert len(waiting_reminders(office, item)) == 1

    comment(office, item, dev(office, 3))  # contestó alguien de afuera: se va la etiqueta
    jobs.tick(office.service)
    wait_for_client(office, item)
    jobs.tick(office.service)
    office.clock = at(10, 16)
    jobs.tick(office.service)
    assert len(waiting_reminders(office, item)) == 2


def test_an_answer_from_someone_else_removes_the_label(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=dev(office, 3))
    wait_for_client(office, item)
    comment(office, item, dev(office, 1))  # el responsable sigue esperando
    assert WAITING_LABEL.label in office.labels(item)
    comment(office, item, dev(office, 3))
    assert WAITING_LABEL.label not in office.labels(item)


def test_the_label_stays_while_open_and_goes_when_closed(office):
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)])
    wait_for_client(office, item)
    office.move(item, "started")
    assert WAITING_LABEL.label in office.labels(item)
    office.move(item, "completed")
    assert WAITING_LABEL.label not in office.labels(item)


def test_waiting_tickets_go_last_in_the_daily_summary(office):
    mine = {"assignees": [dev(office, 1)]}
    waiting = office.ticket("Mirar la base de datos", **mine, priority="urgent")
    office.ticket("Cambiar el dominio", **mine, priority="low")
    wait_for_client(office, waiting)
    text = daily.build(office.service, office.plane.items[office.project_id], dev(office, 1))
    assert text.index("Empezá por este:\nTCK-2") < text.index("TCK-1")
    assert "Urgente · ⏳ esperando al cliente" in text
