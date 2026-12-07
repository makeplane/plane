# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""ausencias, datos faltantes, repetidos, alertas, resumen, aprendizaje y formulario."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from bridge import jobs, report
from bridge.app import create_app
from bridge.bootstrap import bootstrap
from bridge.config import Absence, BridgeConfig, Settings, WorkHours
from bridge.service import TicketService
from bridge.similarity import similarity
from bridge.store import Store, Ticket
from bridge.triage import ticket_text
from bridge.worktime import human_hours, is_working, work_hours_between

from .test_bridge import RecordingNotifier, created_event


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """un momento de diciembre de 2026 en hora argentina (el 7 es lunes)."""
    return datetime(2026, 12, day, tzinfo=UTC) + timedelta(hours=hour + 3, minutes=minute)


class Office:
    """un proyecto armado, con un reloj que se adelanta a mano."""

    def __init__(self, config, plane, client):
        self.plane, self.config = plane, config
        self.project_id = bootstrap(config, client, log=lambda _: None)
        self.clock = at(7, 10)
        self.notifier = RecordingNotifier()
        self.service = TicketService(
            config, client, self.notifier, None, plane_web_url="http://plane.local", now=lambda: self.clock
        )

    def ticket(self, name: str, **fields) -> dict:
        fields = {"created_at": self.clock.isoformat(), **fields}
        item = self.plane.add_item(self.project_id, name=name, **fields)
        assert self.service.handle_event(created_event(item)) == "triaged"
        return item

    def update(self, item: dict, field: str) -> str:
        return self.service.handle_event(
            {"event": "issue", "action": "updated", "data": dict(item), "activity": {"field": field}}
        )

    def move(self, item: dict, group: str) -> str:
        item["state"] = self.plane.state_id(self.project_id, group)
        return self.update(item, "state_id")

    def relabel(self, item: dict, old: str, new: str, keep_old: bool = False) -> str:
        ids = {label["name"]: label["id"] for label in self.plane.labels[self.project_id]}
        item["labels"] = [i for i in item["labels"] if keep_old or i != ids[old]] + [ids[new]]
        return self.update(item, "label_ids")

    def comments(self, item: dict) -> list[str]:
        return [c["comment_html"] for c in self.plane.comments if c["item"] == item["id"]]

    def own_tickets(self) -> list[dict]:
        return [i for i in self.plane.items[self.project_id] if i.get("external_source") == "tickets-bridge"]

    def labels(self, item: dict) -> set[str]:
        return {label["name"] for label in self.plane.labels[self.project_id] if label["id"] in item["labels"]}

    def email(self, item: dict) -> str | None:
        return next((m["email"] for m in self.plane.members if m["id"] in item["assignees"]), None)


@pytest.fixture
def office(config, plane, client) -> Office:
    return Office(config, plane, client)


# -- horario --------------------------------------------------------------------------


def test_work_hours_skip_nights_and_weekends():
    hours = WorkHours()
    assert work_hours_between(hours, at(7, 10), at(7, 12)) == 2
    assert work_hours_between(hours, at(7, 17), at(8, 10)) == 2
    # del viernes a las 17 al lunes a las 10
    assert work_hours_between(hours, at(11, 17), at(14, 10)) == 2
    assert work_hours_between(hours, at(12, 10), at(13, 20)) == 0
    assert is_working(hours, at(7, 9)) and not is_working(hours, at(7, 18)) and not is_working(hours, at(12, 10))


def test_hours_are_shown_as_days_when_long():
    hours = WorkHours()
    assert [human_hours(hours, h) for h in (0.1, 1, 1.5, 9, 27)] == [
        "6 minutos",
        "1 hora",
        "1,5 horas",
        "1 día",
        "3 días",
    ]


def test_clock_times_work_without_quotes_in_yaml():
    # yaml lee 18:00 sin comillas como 1080
    assert WorkHours.model_validate({"from": "09:00", "to": 1080}).end == time(18)


def test_config_rejects_bad_values(config):
    with pytest.raises(ValueError, match="before it starts"):
        Absence.model_validate({"from": "2027-01-20", "to": "2027-01-10"})
    with pytest.raises(ValueError, match="must end after"):
        WorkHours.model_validate({"from": "18:00", "to": "09:00"})
    with pytest.raises(ValueError, match="unknown category"):
        BridgeConfig.model_validate({**config.model_dump(), "duplicates": {"categories": ["nada"]}})


# -- ausencias ------------------------------------------------------------------------


def test_people_on_vacation_do_not_get_tickets(office):
    office.config.teams[2].members[0].away = [Absence(start=date(2026, 12, 7), end=date(2026, 12, 8))]
    # mkt1 es quien sabe de newsletters, pero está de vacaciones hasta el 8
    assert office.email(office.ticket("Newsletter de diciembre")) == "mkt2@tiendanegocio.com"
    office.clock = at(9, 10)
    assert office.email(office.ticket("Newsletter de enero")) == "mkt1@tiendanegocio.com"


def test_nobody_available_leaves_the_ticket_unassigned(office):
    for member in office.config.teams[2].members:
        member.away = [Absence(start=date(2026, 12, 1), end=date(2026, 12, 31))]
    item = office.ticket("Newsletter de diciembre")
    assert item["assignees"] == []
    assert "Sin asignar" in office.comments(item)[0]


# -- datos faltantes ------------------------------------------------------------------


def test_short_errors_get_questions_for_the_author(office):
    author = office.plane.member_id("atc1@tiendanegocio.com")
    item = office.ticket("No anda la web", created_by=author)
    asked = office.comments(item)[-1]
    assert author in asked
    assert "¿En qué página" in asked and "¿A quién le pasa?" in asked and "captura" in asked


def test_only_what_is_missing_is_asked(office):
    item = office.ticket("No anda el checkout al cliente 123", description_html='<image-component src="x"/>')
    assert "Faltan datos" not in office.labels(item)
    item = office.ticket("No anda el carrito al cliente 123")
    assert "captura" in office.comments(item)[-1] and "¿En qué página" not in office.comments(item)[-1]


def test_explained_tickets_and_other_types_get_no_questions(office):
    long_text = (
        "<p>" + "Probé en dos computadoras distintas y en las dos aparece lo mismo después de un rato largo" + "</p>"
    )
    assert "Faltan datos" not in office.labels(office.ticket("No anda la web", description_html=long_text))
    assert "Faltan datos" not in office.labels(office.ticket("Necesito un banner"))


# -- repetidos ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("El checkout no funciona", "No anda el checkout de la web", True),
        ("Se cayó la web", "la página web está caída", True),
        ("Error al imprimir etiquetas", "Falla la impresión de facturas", False),
        ("No anda la web", "La web no carga las fotos de los productos en el celular", False),
        ("No funciona el login", "No funciona el checkout", False),
    ],
)
def test_similarity(config, one, other, same):
    ignored = {k for rule in config.rules if rule.category == "bug" for k in rule.keywords}
    assert (similarity(one, other, ignored) >= config.duplicates.similarity) is same


def test_repeated_errors_point_to_the_first_one_and_share_assignee(office):
    first = office.ticket("El checkout no funciona")
    second = office.ticket("No anda el checkout de la web")
    third = office.ticket("checkout caído")
    for repeated in (second, third):
        assert "Parece el mismo problema que" in office.comments(repeated)[0]
        assert "TCK-1<" in office.comments(repeated)[0]
        assert repeated["assignees"] == first["assignees"]


def test_closed_old_or_different_tickets_are_not_duplicates(office):
    first = office.ticket("El checkout no funciona")
    assert "mismo problema" not in office.comments(office.ticket("No funciona el login"))[0]
    office.move(first, "completed")
    second = office.ticket("No anda el checkout")
    assert "mismo problema" not in office.comments(second)[0]
    office.clock += timedelta(days=4)
    assert "mismo problema" not in office.comments(office.ticket("No anda el checkout"))[0]


# -- alertas --------------------------------------------------------------------------


def test_forgotten_urgent_ticket_warns_assignee_and_then_the_team(office):
    item = office.ticket("El checkout no funciona al cliente 5, adjunto captura")
    before = len(office.comments(item))

    office.clock = at(7, 11)
    jobs.tick(office.service)
    assert len(office.comments(item)) == before

    office.clock = at(7, 12)
    jobs.tick(office.service)
    jobs.tick(office.service)  # no repite el mismo aviso
    warnings = office.comments(item)[before:]
    assert len(warnings) == 1 and "2 horas" in warnings[0]
    assert "Sin atender" in office.labels(item)
    assert office.own_tickets() == []

    office.clock = at(7, 14)
    jobs.tick(office.service)
    (alert,) = office.own_tickets()
    assert alert["name"] == "⏰ TCK-1 necesita que alguien de Desarrollo lo tome"
    assert len(alert["assignees"]) == 3 and office.service.state_group(alert) == "completed"
    assert any("Sin empezar" in m for m in office.notifier.messages)


def test_unassigned_ticket_warns_the_whole_team_at_once(office):
    office.config.auto_assign = False
    office.ticket("El checkout no funciona")
    office.clock = at(7, 12)
    jobs.tick(office.service)
    assert len(office.own_tickets()[0]["assignees"]) == 3


def test_alert_labels_are_removed_when_somebody_starts(office):
    item = office.ticket("No anda la web")
    assert "Faltan datos" in office.labels(item)
    office.clock = at(8, 12)
    jobs.tick(office.service)
    assert {"Faltan datos", "Sin atender"} <= office.labels(item)
    office.move(item, "started")
    assert office.labels(item) == {"Equipo: Desarrollo", "Tipo: Error", "Tiempo: 1 día", "Dificultad: 3"}


def test_no_warning_when_started_or_out_of_hours(office):
    started = office.ticket("El checkout no funciona")
    office.move(started, "started")
    waiting = office.ticket("Se cayó el servidor")
    counts = [len(office.comments(i)) for i in (started, waiting)]
    office.clock = at(7, 22)
    jobs.tick(office.service)
    assert [len(office.comments(i)) for i in (started, waiting)] == counts
    office.clock = at(8, 9)
    jobs.tick(office.service)
    assert [len(office.comments(i)) for i in (started, waiting)] == [counts[0], counts[1] + 1]


def test_low_priorities_have_no_warning(office):
    item = office.ticket("Una idea para más adelante, sin apuro")
    before = len(office.comments(item))
    office.clock = at(30, 12)
    jobs.tick(office.service)
    assert len(office.comments(item)) == before


# -- resumen --------------------------------------------------------------------------


def test_weekly_report_counts_and_compares_times(office):
    office.config.weekly_report.to = ["dev1@tiendanegocio.com"]
    jobs.tick(office.service)  # recién instalado: no hay nada para contar
    assert office.own_tickets() == []

    item = office.ticket("Se rompió el botón de la web")
    office.ticket("Necesito un banner para instagram")
    office.move(item, "started")
    office.clock = at(9, 10)
    office.move(item, "completed")

    office.clock = at(14, 8)
    jobs.tick(office.service)
    assert office.own_tickets() == []
    office.clock = at(14, 9, 5)
    jobs.tick(office.service)
    jobs.tick(office.service)
    (summary,) = office.own_tickets()
    text = summary["description_html"]
    assert summary["name"] == "Resumen semanal del 07/12 al 14/12"
    assert "Entraron 2, se resolvieron 1 y quedan 1 abiertos." in text
    assert "Tipo: Error: se estimó 1 día y tardó 2 días" in text
    assert office.plane.member_id("dev1@tiendanegocio.com") in summary["assignees"]
    # queda en su columna, que cuenta como terminada
    column = next(s for s in office.plane.states[office.project_id] if s["id"] == summary["state"])
    assert column["name"] == "Resúmenes" and office.service.state_group(summary) == "completed"
    # el resumen no se clasifica como si fuera un pedido
    assert office.service.handle_event(created_event(summary)) == "ignored: own ticket"


def test_closed_tickets_do_not_go_to_the_summaries_column(office):
    names = [state["name"] for state in office.plane.states[office.project_id]]
    assert names.count("Resúmenes") == 1
    # aunque la columna quede primera, terminar un ticket lo manda a la de siempre
    states = office.plane.states[office.project_id]
    states.insert(0, states.pop(names.index("Resúmenes")))
    office.service.context(refresh=True)
    item = office.ticket("Se rompió el botón de la web", assignees=[office.plane.member_id("dev1@tiendanegocio.com")])
    office.service.finish(str(item["id"]), office.plane.member_id("dev1@tiendanegocio.com"))
    column = next(s for s in states if s["id"] == item["state"])
    assert column["name"] != "Resúmenes" and column["group"] == "completed"


def test_without_the_column_the_summary_goes_to_done(config, plane, client):
    office = Office(config, plane, client)
    plane.states[office.project_id] = [s for s in plane.states[office.project_id] if s["name"] != "Resúmenes"]
    office.service.context(refresh=True)
    report.publish(office.service, at(14, 9))
    (summary,) = office.own_tickets()
    assert office.service.state_group(summary) == "completed"


def test_report_title_and_lines_without_tickets(office):
    title, lines = report.build(office.service, at(14, 9))
    assert title.startswith("Resumen semanal") and lines == ["Entraron 0, se resolvieron 0 y quedan 0 abiertos."]


# -- aprendizaje ----------------------------------------------------------------------


def teach(office, *names: str, **kwargs) -> None:
    for name in names:
        item = office.ticket(name)
        assert office.relabel(item, "Equipo: Atención al cliente", "Equipo: Desarrollo", **kwargs) == "correction saved"


@pytest.mark.parametrize("keep_old", [False, True])
def test_repeated_corrections_suggest_the_shared_word(office, keep_old):
    office.config.learning.reviewer = "dev1@tiendanegocio.com"
    teach(office, "El posnet hace ruido", keep_old=keep_old)
    assert office.own_tickets() == []
    teach(office, "Batería del posnet agotada", keep_old=keep_old)
    (proposal,) = office.own_tickets()
    assert proposal["name"] == "¿Agregar la palabra “posnet” a “Equipo: Desarrollo”?"
    assert proposal["assignees"] == [office.plane.member_id("dev1@tiendanegocio.com")]
    assert "TCK-1" in proposal["description_html"] and "Done" in proposal["description_html"]


def test_word_is_used_only_while_accepted(office):
    teach(office, "El posnet hace ruido", "Batería del posnet agotada")
    (proposal,) = office.own_tickets()

    def team_of(name: str) -> str:
        return office.service.store.ticket(office.ticket(name)["id"]).team

    assert team_of("posnet lento") == "atencion"
    assert office.move(proposal, "completed") == "suggestion answered"
    # "cliente" vota a atención: en el empate gana la palabra aprendida
    assert team_of("posnet del cliente 8") == "dev"
    office.move(proposal, "unstarted")
    assert team_of("otro posnet lento") == "atencion"


def test_rejected_words_are_not_suggested_again(office):
    teach(office, "El posnet hace ruido", "Batería del posnet agotada")
    office.move(office.own_tickets()[0], "cancelled")
    teach(office, "posnet bloqueado")
    assert len(office.own_tickets()) == 1


def test_words_that_also_appear_in_right_tickets_are_not_suggested(office):
    for name in ("local centro cerrado", "local norte cerrado", "local sur cerrado"):
        office.ticket(name)
    teach(office, "cable del local", "enchufe del local")
    assert office.own_tickets() == []


def test_undoing_a_correction_forgets_it(office):
    item = office.ticket("El posnet hace ruido")
    office.relabel(item, "Equipo: Atención al cliente", "Equipo: Desarrollo")
    office.relabel(item, "Equipo: Desarrollo", "Equipo: Atención al cliente")
    ticket = office.service.store.ticket(item["id"])
    assert ticket.final_team == ticket.team


def test_own_label_changes_are_not_corrections(office):
    item = office.ticket("El checkout no funciona")
    assert office.update(item, "labels") == "ignored"


def test_team_chosen_by_the_author_is_respected(office):
    marketing = next(l["id"] for l in office.plane.labels[office.project_id] if l["name"] == "Equipo: Marketing")
    item = office.ticket("El checkout no funciona", labels=[marketing])
    names = {l["id"]: l["name"] for l in office.plane.labels[office.project_id]}
    assert [names[i] for i in item["labels"] if names[i].startswith("Equipo")] == ["Equipo: Marketing"]
    assert office.email(item).startswith("mkt")


# -- memoria --------------------------------------------------------------------------


def test_the_same_event_twice_is_triaged_once(office):
    item = office.ticket("El checkout no funciona")
    comments = len(office.comments(item))
    assert office.service.handle_event(created_event(item)) == "ignored: already triaged"
    assert len(office.comments(item)) == comments


def test_memory_survives_a_restart(tmp_path):
    path = str(tmp_path / "bridge.db")
    ticket = Ticket("a", 1, "n", "t", "dev", None, None, "dev", None, created_at=at(7, 10))
    assert Store(path).add_ticket(ticket)
    again = Store(path)
    assert again.ticket("a") == ticket
    again.delete_ticket("a")
    assert again.tickets() == []


def test_missed_events_are_recovered_by_the_clock(office):
    done, gone = office.ticket("El checkout no funciona"), office.ticket("Se cayó el servidor")
    done["state"] = office.plane.state_id(office.project_id, "completed")
    office.plane.items[office.project_id].remove(gone)
    office.clock += timedelta(hours=1)
    jobs.tick(office.service)
    assert office.service.store.ticket(done["id"]).completed_at == office.clock
    assert office.service.store.ticket(gone["id"]).closed


# -- formulario -----------------------------------------------------------------------


@pytest.fixture
def web(office) -> TestClient:
    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k", webhook_secret="s")
    return TestClient(create_app(service=office.service, settings=settings))


def test_form_creates_a_ticket_for_the_person(office, web):
    person = office.plane.member_id("atc2@tiendanegocio.com")
    assert person in web.get("/").text
    answer = web.post(
        "/pedidos",
        json={"person": person, "title": "No anda la web", "details": "<b>hola</b>\nchau", "due": "2026-12-20"},
    )
    assert answer.json() == {"ref": "TCK-1", "url": "http://plane.local/tienda/browse/TCK-1/", "problems": []}
    (item,) = office.plane.items[office.project_id]
    assert item["target_date"] == "2026-12-20" and "&lt;b&gt;hola" in item["description_html"]
    assert ticket_text(item) == "No anda la web\n<b>hola</b> chau"
    # las preguntas van para quien lo pidió y no para la cuenta del servicio
    item["created_by"] = office.plane.member_id("dev1@tiendanegocio.com")
    office.service.handle_event(created_event(item))
    assert person in office.comments(item)[-1]


@pytest.mark.parametrize("change", [{"person": "nadie"}, {"title": "  "}, {"due": "mañana"}])
def test_form_rejects_bad_requests(office, web, change):
    good = {"person": office.plane.member_id("atc2@tiendanegocio.com"), "title": "No anda la web"}
    assert web.post("/pedidos", json={**good, **change}).status_code == 422
    assert web.post("/pedidos", data=good).status_code == 422
    assert office.plane.items[office.project_id] == []


def test_form_can_be_turned_off(office, web):
    office.config.form = None
    assert web.get("/").status_code == 404
    assert web.get("/docs").status_code == 404
