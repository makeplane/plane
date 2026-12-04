# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""guías por tema y casos parecidos ya resueltos."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from bridge.config import Guide
from bridge.guidance import find_guide

from .test_features import Office


@pytest.fixture
def office(config, plane, client) -> Office:
    config.notifications.notify_on = ["created"]
    return Office(config, plane, client)


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("Pago rechazado en el pedido 7284", "Pago rechazado"),
        ("cliente tuvo problema con inicio de sesion", "No puede entrar a su cuenta"),
        ("No le anda el checkout", "El checkout no funciona"),
        ("Cambiar el color del checkout", None),  # falta alguna de and_keywords
        ("Comprar café", None),
    ],
)
def test_guide_for_each_text(config, text, title):
    guide = find_guide(config.guides, text)
    assert (guide and guide.title) == title


def test_guide_with_more_words_wins_and_ties_go_to_the_first():
    one = Guide(title="uno", keywords=["pago"], steps=["a"])
    two = Guide(title="dos", keywords=["pago", "tarjeta"], steps=["b"])
    assert find_guide([one, two], "pago con tarjeta") is two
    assert find_guide([one, two], "pago en efectivo") is one


def test_guide_rejects_unknown_keys_and_empty_steps():
    with pytest.raises(ValidationError):
        Guide(title="x", keywords=["pago"], steps=["a"], and_keyword=["error"])
    with pytest.raises(ValidationError):
        Guide(title="x", keywords=["pago"], steps=[])


def test_steps_go_to_the_chat_and_to_the_ticket(office):
    office.config.guides = [Guide(title="Pagos", keywords=["pago"], steps=["Mirá el <motivo>", "Avisale"])]
    item = office.ticket("Pago rechazado")
    assert "💡 Qué podés hacer (Pagos)\n1. Mirá el <motivo>\n2. Avisale" in office.notifier.messages[-1]
    assert "<ol><li>Mirá el &lt;motivo&gt;</li><li>Avisale</li></ol>" in office.comments(item)[1]


def test_solved_case_is_linked(office):
    office.config.guides = []
    old = office.ticket("La impresora de etiquetas no imprime")
    assert "ya resuelto" not in office.notifier.messages[-1]
    office.move(old, "completed")

    office.clock += timedelta(days=10)
    item = office.ticket("No imprime la impresora de etiquetas")
    url = f"http://plane.local/tienda/browse/TCK-{old['sequence_id']}/"
    assert f"🔎 Parecido, ya resuelto: TCK-{old['sequence_id']} ({url})" in office.notifier.messages[-1]
    assert f'<a href="{url}">' in office.comments(item)[1]


@pytest.mark.parametrize("reason", ["abierto", "cancelado", "viejo", "distinto", "apagado"])
def test_other_tickets_are_not_solved_cases(office, reason):
    office.config.guides = []
    old = office.ticket("La impresora de etiquetas no imprime")
    if reason != "abierto":
        office.move(old, "cancelled" if reason == "cancelado" else "completed")
    if reason == "apagado":
        office.config.solved_cases = None
    office.clock += timedelta(days=200 if reason == "viejo" else 10)
    office.ticket("Cambiar la foto del equipo" if reason == "distinto" else "No imprime la impresora de etiquetas")
    assert "ya resuelto" not in office.notifier.messages[-1]
