# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""cómo se resolvió, mis pedidos, aviso al admin, primera respuesta y la página de ayuda."""

from __future__ import annotations

from datetime import timedelta

import httpx
import pytest

from bridge import dashboard, jobs
from bridge.config import Health

from . import test_similar, test_telegram
from .test_features import at
from .test_telegram import ANA, BETO, comment, dev, message

# la oficina con telegram (dev1 y dev2 tienen chat) y el formulario
office, bot, chat, _calls, web = (
    test_telegram.office,
    test_telegram.bot,
    test_telegram.chat,
    test_telegram._calls,
    test_similar.web,
)


def question_for(office) -> dict:
    """la pregunta de cómo se resolvió, como la ve telegram cuando le responden."""
    text = next(m for m in reversed(office.notifier.messages) if m.startswith("✍️"))
    return {"text": text, "from": {"is_bot": True}}


def solve(office, bot, name: str, how: str) -> dict:
    item = office.ticket(name, assignees=[dev(office, 1)])
    office.move(item, "completed")
    bot.handle({"message": message(ANA, how, reply_to_message=question_for(office))})
    return item


# -- ¿cómo lo resolviste? -------------------------------------------------------------


def test_closing_asks_the_assignee_how_it_was_solved(office, bot, chat):
    item = office.ticket("La impresora de etiquetas no imprime", assignees=[dev(office, 1)])
    office.move(item, "completed")
    asked = [chats for chats, text in zip(office.notifier.chats, office.notifier.messages) if text.startswith("✍️")]
    assert asked == [["1"]]
    assert question_for(office)["text"].startswith("✍️ TCK-1: ¿cómo lo resolviste?\nLa impresora de etiquetas")

    original = question_for(office)
    bot.handle({"message": message(ANA, "Cambié el rollo de etiquetas", reply_to_message=original)})
    assert chat.last("sendMessage")["text"] == "📝 Anotado en TCK-1. ¡Gracias! Le va a servir al próximo."
    assert "<p>Cómo se resolvió:</p><p>Cambié el rollo de etiquetas</p>" in office.comments(item)[-1]
    assert office.service.store.ticket(item["id"]).resolution == "Cambié el rollo de etiquetas"


def test_the_answer_shows_up_in_the_next_similar_ticket(office, bot, chat, web):
    office.config.guides = []
    solve(office, bot, "La impresora de etiquetas no imprime", "Cambié el rollo de etiquetas")
    office.clock += timedelta(days=1)

    new = office.ticket("No imprime la impresora de etiquetas")
    assert any("Así se resolvió: Cambié el rollo de etiquetas" in c for c in office.comments(new))
    solved = web.post("/parecidos", json={"title": "No imprime la impresora de etiquetas"}).json()["solved"]
    assert solved["ref"] == "TCK-1" and solved["how"] == "Cambié el rollo de etiquetas"
    bot.handle({"message": message(BETO, "No imprime la impresora de etiquetas")})
    assert "\nAsí se resolvió: Cambié el rollo de etiquetas" in chat.last("sendMessage")["text"]


def test_a_plane_comment_starting_with_solution_counts(office):
    item = office.ticket("La impresora de etiquetas no imprime", assignees=[dev(office, 3)])
    comment(office, item, dev(office, 3), "<p>Solución: reinicié la impresora</p>")
    assert office.service.store.ticket(item["id"]).resolution == "reinicié la impresora"
    comment(office, item, dev(office, 3), "<p>La solución es otra</p>")
    assert office.service.store.ticket(item["id"]).resolution == "reinicié la impresora"


@pytest.mark.parametrize("reason", ["sin telegram", "apagado", "ya contado", "cancelado"])
def test_when_nobody_is_asked(office, reason):
    item = office.ticket("La impresora no imprime", assignees=[dev(office, 3 if reason == "sin telegram" else 1)])
    if reason == "apagado":
        office.config.solved_cases.ask_how = False
    if reason == "ya contado":
        office.service.store.update_ticket(item["id"], resolution="ya está")
    office.move(item, "cancelled" if reason == "cancelado" else "completed")
    assert not any(text.startswith("✍️") for text in office.notifier.messages)


# -- mis pedidos ------------------------------------------------------------------------


def test_my_requests_page(office, web):
    person = dev(office, 2)
    web.post("/pedidos", json={"person": person, "title": "Cambiar el banner de la home"})
    other = office.ticket("El checkout no funciona", assignees=[dev(office, 1)], created_by=dev(office, 3))
    web.post(f"/pedidos/{other['id']}/sumarme", json={"person": person, "title": "No anda el checkout"})
    office.ticket("Algo de otra persona", created_by=dev(office, 3))

    page = web.get(f"/mispedidos?persona={person}").text
    assert "TCK-1</a> Cambiar el banner de la home" in page and "TCK-2</a> El checkout no funciona" in page
    assert "Algo de otra persona" not in page
    assert "Lo tiene: dev1@tiendanegocio.com · te sumaste" in page
    # los cerrados van al final, y los viejos ya no
    office.move(other, "completed")
    page = web.get(f"/mispedidos?persona={person}").text
    assert page.index("TCK-1") < page.index('estado cerrado">Resuelto')
    office.clock += timedelta(days=31)
    assert "TCK-2" not in web.get(f"/mispedidos?persona={person}").text


def test_my_requests_without_a_person_or_with_an_unknown_one(office, web):
    page = web.get("/mispedidos").text
    assert "¿Quién sos?" in page and "Lo tiene" not in page
    assert web.get("/mispedidos?persona=nadie").status_code == 404
    assert "No tenés pedidos" in web.get(f"/mispedidos?persona={dev(office, 2)}").text
    office.config.form = None
    assert web.get("/mispedidos").status_code == 404


def test_my_requests_in_telegram(office, bot, chat, web):
    web.post("/pedidos", json={"person": dev(office, 2), "title": "Cambiar el banner de la home"})
    bot.handle({"message": message(BETO, "/mispedidos")})
    text = chat.last("sendMessage")["text"]
    assert text.startswith("📋 Tus pedidos\n\n• Todavía no empezó: TCK-1 Cambiar el banner de la home")
    bot.handle({"message": message(ANA, "/mispedidos")})
    assert chat.last("sendMessage")["text"].startswith("No tenés pedidos")


# -- aviso al admin -----------------------------------------------------------------------


def test_the_admin_hears_when_checks_keep_failing_and_when_they_are_back(office, monkeypatch):
    office.config.health = Health(notify=["dev1@tiendanegocio.com"], after_failures=2)
    works = office.service.plane.list_work_items

    def down(_project_id):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(office.service.plane, "list_work_items", down)
    jobs.tick(office.service)
    assert not any("Tickets:" in m for m in office.notifier.messages)
    jobs.tick(office.service)
    jobs.tick(office.service)  # no repite
    alerts = [(c, m) for c, m in zip(office.notifier.chats, office.notifier.messages) if "Tickets:" in m]
    assert alerts == [
        (["1"], "⚠️ Tickets: algo no anda hace 10 minutos.\n• no pude hablar con Plane\n\nMirá los logs del servicio.")
    ]

    monkeypatch.setattr(office.service.plane, "list_work_items", works)
    jobs.tick(office.service)
    jobs.tick(office.service)
    assert [m for m in office.notifier.messages if "Tickets:" in m][1:] == ["✅ Tickets: volvió a andar."]


def test_without_health_settings_nobody_is_told(office, monkeypatch):
    office.config.health = None
    monkeypatch.setattr(
        office.service.plane, "list_work_items", lambda _: (_ for _ in ()).throw(httpx.ConnectError("x"))
    )
    for _ in range(5):
        jobs.tick(office.service)
    assert not any("Tickets:" in m for m in office.notifier.messages)


# -- primera respuesta ------------------------------------------------------------------


def test_first_response_counts_the_first_answer_from_someone_else(office, web):
    requester = dev(office, 3)
    item = office.ticket("Cambiar el dominio", assignees=[dev(office, 1)], created_by=requester)
    office.clock = at(7, 11)
    comment(office, item, requester, "<p>¿Alguna novedad?</p>")  # quien lo pidió no cuenta
    web.post(f"/pedidos/{item['id']}/sumarme", json={"person": dev(office, 2), "title": "Lo mismo"})  # ni quien se suma
    assert office.service.store.ticket(item["id"]).first_response_at is None
    office.clock = at(7, 12)
    comment(office, item, dev(office, 1), "<p>Ya lo miro</p>")
    office.clock = at(7, 15)
    comment(office, item, dev(office, 1), "<p>Listo</p>")
    assert office.service.store.ticket(item["id"]).first_response_at == at(7, 12)

    numbers = dashboard.build(office.service, 4)
    assert numbers.first_response == "2 horas"
    assert [team.first_response for team in numbers.teams if team.entered] == ["2 horas"]
    assert "<dt>Primera respuesta</dt><dd>2 horas</dd>" in dashboard.render("Números", numbers, 4)


# -- ayuda ------------------------------------------------------------------------------


def test_help_page_lists_guides_and_how_others_were_solved(office, bot, web):
    solve(office, bot, "La impresora de etiquetas no imprime", "Cambié el <rollo>")
    office.ticket("Otro sin contar", assignees=[dev(office, 1)])
    page = web.get("/ayuda").text
    assert "<summary>Pago rechazado</summary>" in page
    assert "<li>Fijate en el medio de pago el motivo del rechazo.</li>" in page  # lo de try_first
    assert "<summary>TCK-1 La impresora de etiquetas no imprime</summary><p>Cambié el &lt;rollo&gt;</p>" in page
    assert "Otro sin contar" not in page and 'id="buscar"' in page


def test_help_page_without_anything(office, web):
    office.config.guides = []
    assert "Todavía no hay guías ni casos resueltos." in web.get("/ayuda").text


def test_an_old_database_gets_the_new_columns(tmp_path):
    import sqlite3

    from bridge.store import Store

    path = str(tmp_path / "vieja.db")
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE tickets (id TEXT PRIMARY KEY, sequence_id INTEGER, name TEXT NOT NULL, text TEXT NOT NULL, "
        "team TEXT NOT NULL, category TEXT, estimate TEXT, final_team TEXT NOT NULL, final_category TEXT, "
        "duplicate_of TEXT, created_at TEXT NOT NULL, started_at TEXT, completed_at TEXT, "
        "closed INTEGER NOT NULL DEFAULT 0, reminders INTEGER NOT NULL DEFAULT 0)"
    )
    old.execute(
        "INSERT INTO tickets (id, name, text, team, final_team, created_at) VALUES ('1', 'a', 'a', 'x', 'x', ?)",
        (at(7, 10).isoformat(),),
    )
    old.commit()
    old.close()
    store = Store(path)
    (ticket,) = store.tickets()
    assert ticket.resolution is None and ticket.first_response_at is None
    store.update_ticket("1", resolution="listo")
    assert Store(path).ticket("1").resolution == "listo"
