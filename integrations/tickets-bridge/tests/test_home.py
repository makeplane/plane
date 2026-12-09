# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""los datos para los widgets del inicio de plane."""

from __future__ import annotations

from datetime import timedelta

from . import test_similar, test_telegram
from .test_follow_up import solve
from .test_telegram import dev

office, bot, chat, _calls, web = (
    test_telegram.office,
    test_telegram.bot,
    test_telegram.chat,
    test_telegram._calls,
    test_similar.web,
)


def test_home_brings_everything_for_the_person(office, bot, web):
    person = dev(office, 2)
    web.post("/pedidos", json={"person": person, "title": "Cambiar el banner de la home"})
    # el plane de prueba no le pone fecha a lo que se crea por la api
    (pedido,) = [i for items in office.plane.items.values() for i in items]
    pedido["created_at"] = office.clock.isoformat()
    office.clock += timedelta(hours=2)
    taken = office.ticket("El checkout no funciona", assignees=[dev(office, 1)])
    office.service.store.update_ticket(taken["id"], reminders=2)
    solve(office, bot, "La impresora de etiquetas no imprime", "Cambié el rollo")

    data = web.get(f"/inicio?persona={person}").json()
    assert data["form"] is True
    assert [(r["ref"], r["name"], r["status"]) for r in data["requests"]] == [
        ("TCK-1", "Cambiar el banner de la home", "Todavía no empezó")
    ]
    # el del banner no lo tiene nadie; el del checkout sí, y el resuelto ya no cuenta
    assert [(r["ref"], r["name"]) for r in data["unassigned"]] == [("TCK-1", "Cambiar el banner de la home")]
    assert data["unassigned"][0]["waiting"] == "2 horas"
    assert data["unassigned"][0]["url"] == "http://plane.local/tienda/browse/TCK-1/"
    assert [(r["ref"], r["reminders"]) for r in data["alerts"]] == [("TCK-2", 2)]
    assert [(r["ref"], r["how"]) for r in data["solved"]] == [("TCK-3", "Cambié el rollo")]
    # el del formulario entra a los números cuando llega el aviso de plane, que acá no se manda
    assert data["numbers"]["entered"] == 2 and data["numbers"]["resolved"] == 1


def test_home_without_a_known_person_or_dashboard(office, web):
    office.config.dashboard = None
    data = web.get("/inicio?persona=nadie").json()
    assert data["requests"] == [] and data["numbers"] is None
    assert web.get("/inicio").json()["requests"] == []


def test_only_plane_can_read_it_from_the_browser(office, web):
    assert web.get("/inicio", headers={"Origin": "http://plane.local:3003"}).headers["access-control-allow-origin"] == (
        "http://plane.local:3003"
    )
    assert "access-control-allow-origin" not in web.get("/inicio", headers={"Origin": "https://otro.sitio"}).headers
    assert "access-control-allow-origin" not in web.get("/inicio").headers


def test_every_page_has_the_plane_style_and_the_logo(office, web):
    for path, current in [("/", "/"), ("/mispedidos", "/mispedidos"), ("/ayuda", "/ayuda"), ("/numeros", "/numeros")]:
        page = web.get(path).text
        assert '<link rel="stylesheet" href="/marca/plane.css" />' in page
        assert 'class="tn-barra"' in page and "/marca/logo-claro.svg" in page
        assert f'<a href="{current}" aria-current=page>' in page
        assert "{{" not in page
    # el cohete de carga va en el formulario, que es donde se manda algo
    assert 'src="/marca/cohete.gif"' in web.get("/").text
    for name in ("plane.css", "logo-claro.svg", "logo-oscuro.svg", "cohete.gif", "inter.woff2", "favicon.png"):
        assert web.get(f"/marca/{name}").status_code == 200


def test_the_bar_only_lists_what_is_turned_on(office, web):
    office.config.dashboard = None
    assert 'href="/numeros"' not in web.get("/").text
