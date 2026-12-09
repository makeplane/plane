# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""lo que el tablero de plane le suma a cada tarjeta: el límite según la prioridad y si está quieta."""

from __future__ import annotations

from datetime import timedelta

from bridge import board
from bridge.config import Board

from . import test_similar, test_telegram
from .test_features import at

office, web = test_telegram.office, test_similar.web


def times(office, item) -> dict:
    return board.build(office.service)["tickets"].get(item["id"], {})


def test_the_limit_goes_from_ok_to_soon_to_late(office):
    office.config.board = Board(limits={"urgent": 4, "high": 18}, still_after=None)
    item = office.ticket("Algo urgente")
    item["priority"] = "urgent"

    office.clock += timedelta(hours=2)
    assert times(office, item)["limit"] == {"level": "ok", "text": "Quedan 2 horas"}
    office.clock += timedelta(hours=1)
    assert times(office, item)["limit"] == {"level": "soon", "text": "Quedan 1 hora"}
    office.clock += timedelta(hours=3)
    assert times(office, item)["limit"] == {"level": "late", "text": "Vencido hace 2 horas"}

    # las prioridades sin límite no muestran nada
    item["priority"] = "low"
    assert times(office, item) == {}


def test_the_limit_only_counts_working_hours(office):
    office.config.board = Board(limits={"high": 18}, still_after=None)
    office.clock = at(11, 10)  # viernes
    item = office.ticket("Algo para el lunes")
    item["priority"] = "high"
    office.clock = at(14, 10)  # el lunes siguiente: el fin de semana no cuenta
    assert times(office, item)["limit"]["text"] == "Quedan 1 día"


def test_a_ticket_without_changes_is_marked_as_still(office):
    office.config.board = Board(still_after=2)
    item = office.ticket("Revisar el stock")
    office.clock += timedelta(days=1)
    assert times(office, item) == {}
    office.clock += timedelta(days=1)
    assert times(office, item) == {"still": "Sin cambios hace 2 días"}

    item["updated_at"] = office.clock.isoformat()
    assert times(office, item) == {}


def test_closed_and_waiting_tickets_are_left_alone(office):
    office.config.board = Board(limits={"urgent": 1}, still_after=1)
    closed = office.ticket("Ya está")
    waiting = office.ticket("Le escribimos al cliente")
    for item in (closed, waiting):
        item["priority"] = "urgent"
    office.move(closed, "completed")
    waiting_label = next(l["id"] for l in office.plane.labels[office.project_id] if l["name"] == "Esperando al cliente")
    waiting["labels"] = [*waiting["labels"], waiting_label]
    office.clock += timedelta(days=3)
    assert board.build(office.service)["tickets"] == {}


def test_without_the_block_nothing_is_shown(office):
    office.config.board = None
    office.ticket("Cualquier cosa")
    office.clock += timedelta(days=10)
    assert board.build(office.service) == {"tickets": {}}


def test_plane_reads_it_from_the_browser(office, web):
    office.config.board = Board(limits={"urgent": 4})
    item = office.ticket("Algo urgente")
    item["priority"] = "urgent"
    answer = web.get("/tablero", headers={"Origin": "http://plane.local:3003"})
    assert answer.headers["access-control-allow-origin"] == "http://plane.local:3003"
    assert answer.json()["tickets"][item["id"]]["limit"]["level"] == "ok"
