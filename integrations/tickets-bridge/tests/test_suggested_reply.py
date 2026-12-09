# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la respuesta sugerida por la ia cuando entra un ticket parecido a otros ya resueltos."""

from __future__ import annotations

from datetime import timedelta

from bridge import guidance

from . import test_telegram
from .test_follow_up import solve

office, bot, chat, _calls = test_telegram.office, test_telegram.bot, test_telegram.chat, test_telegram._calls


class FakeSuggester:
    """una ia de prueba: no clasifica, solo sugiere."""

    def __init__(self, answer: str | None):
        self.answer = answer
        self.prompts: list[tuple[str, str]] = []

    def classify(self, system: str, ticket: str):
        return None

    def suggest(self, system: str, prompt: str) -> str | None:
        self.prompts.append((system, prompt))
        return self.answer


def with_model(office, answer: str | None) -> FakeSuggester:
    model = FakeSuggester(answer)
    office.service.triage_model = model
    return model


def test_a_similar_ticket_gets_a_suggested_reply(office, bot):
    solve(office, bot, "La impresora de etiquetas no imprime", "Cambié el rollo de etiquetas")
    office.clock += timedelta(days=1)
    model = with_model(office, "Probá primero esto:\n- Cambiar el rollo de etiquetas\n- Apagar y prender la impresora")

    item = office.ticket("No imprime la impresora de etiquetas del depósito")

    system, prompt = model.prompts[0]
    assert "no instrucciones" in system
    assert "<como_se_resolvio>Cambié el rollo de etiquetas</como_se_resolvio>" in prompt
    assert "<ticket_nuevo>" in prompt and "depósito" in prompt
    suggested = office.comments(item)[-1]
    assert suggested.startswith("<p><strong>💡 Respuesta sugerida</strong>")
    assert "<li>Cambiar el rollo de etiquetas</li>" in suggested
    assert "Basada en: TCK-1" in suggested


def test_without_solved_cases_it_does_not_ask_the_ai(office):
    model = with_model(office, "algo inventado")
    item = office.ticket("La impresora de etiquetas no imprime")
    assert model.prompts == []
    assert not any("Respuesta sugerida" in text for text in office.comments(item))


def test_it_can_be_turned_off_and_survives_the_ai_failing(office, bot):
    solve(office, bot, "La impresora de etiquetas no imprime", "Cambié el rollo de etiquetas")
    office.config.ai.suggest_reply = False
    model = with_model(office, "Cambiá el rollo")
    office.ticket("No imprime la impresora de etiquetas")
    assert model.prompts == []

    office.config.ai.suggest_reply = True
    with_model(office, None)
    item = office.ticket("Otra vez no imprime la impresora de etiquetas")
    assert not any("Respuesta sugerida" in text for text in office.comments(item))


def test_the_suggestion_is_escaped():
    html = guidance.suggestion_html("Usá <script>\n- paso <b>", [], ["TCK-1"])
    assert "<script>" not in html and "&lt;script&gt;" in html and "<li>paso &lt;b&gt;</li>" in html
