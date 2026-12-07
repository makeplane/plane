# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""orienta a quien recibe un ticket: los pasos que escribió el equipo y un caso parecido ya resuelto."""

from __future__ import annotations

import html
from collections.abc import Iterable
from datetime import datetime, timedelta

from .config import Guide, SolvedCases
from .keywords import find_keywords
from .similarity import similarity
from .store import Ticket

# la pregunta que se le hace al responsable al cerrar un ticket. telegram la reconoce cuando le contestan
RESOLUTION_QUESTION = "¿cómo lo resolviste?"
# en un comentario de plane, empezar así deja anotado cómo se resolvió
RESOLUTION_PREFIXES = ("solucion:", "como se resolvio:")
MAX_RESOLUTION = 500


def ticket_similarity(text: str, other: Ticket, ignored: set[str]) -> float:
    """compara los títulos y los textos completos, y se queda con lo que más se parece."""
    titles = similarity(text.split("\n")[0], other.name, ignored)
    return max(titles, similarity(text, other.text, ignored))


# busca la guía del problema en el bloque guides de config.yaml
def find_guide(guides: Iterable[Guide], text: str) -> Guide | None:
    """la guía con más palabras en el ticket; si empatan, la de más arriba. una sola, para no mezclar pasos."""

    def votes(guide: Guide) -> int:
        if guide.and_keywords and not find_keywords(text, guide.and_keywords):
            return 0
        return len(find_keywords(text, guide.keywords))

    best = max(guides, key=votes, default=None)
    return best if best and votes(best) else None


# busca un ticket parecido que ya se resolvió (bloque solved_cases)
def find_solved(
    settings: SolvedCases | None, tickets: Iterable[Ticket], text: str, ignored: set[str], now: datetime
) -> Ticket | None:
    """el ticket resuelto más parecido; si empatan, el último que se resolvió."""
    if settings is None:
        return None
    since = now - timedelta(days=settings.days)
    solved = [
        (ticket_similarity(text, ticket, ignored), ticket.completed_at, ticket)
        for ticket in tickets
        if ticket.completed_at and ticket.completed_at >= since
    ]
    best = max(solved, key=lambda found: found[:2], default=None)
    return best[2] if best and best[0] >= settings.similarity else None


def chat_text(guide: Guide | None, solved: Ticket | None, solved_ref: str) -> str:
    """lo que se suma al aviso del chat. vacío si no hay nada para orientar."""
    text = ""
    if guide:
        steps = "\n".join(f"{number}. {step}" for number, step in enumerate(guide.steps, start=1))
        text += f"\n\n💡 Qué podés hacer ({guide.title})\n{steps}"
    if solved:
        text += f"\n\n🔎 Parecido, ya resuelto: {solved_ref} {solved.name}"
        if solved.resolution:
            text += f"\nAsí se resolvió: {solved.resolution}"
    return text


def comment_html(guide: Guide | None, solved: Ticket | None, solved_link: str) -> str:
    """lo mismo, como comentario del ticket. ``solved_link`` ya viene en html."""
    text = ""
    if guide:
        steps = "".join(f"<li>{html.escape(step)}</li>" for step in guide.steps)
        text += f"<p><strong>Qué podés hacer</strong> ({html.escape(guide.title)})</p><ol>{steps}</ol>"
    if solved and solved.resolution:
        text += (
            f"<p>Parecido, ya resuelto: {solved_link} ({html.escape(solved.name)}). "
            f"Así se resolvió: {html.escape(solved.resolution)}</p>"
        )
    elif solved:
        text += f"<p>Parecido, ya resuelto: {solved_link} ({html.escape(solved.name)}). Fijate cómo se solucionó.</p>"
    return text
