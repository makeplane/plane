# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""aprende de las correcciones: si varios tickets se corrigen igual, propone una palabra nueva.

la propuesta es un ticket más de plane. pasarlo a un estado terminado la acepta, cancelarlo la rechaza
y volver a abrirlo la deja sin efecto. nada se aplica solo.
"""

from __future__ import annotations

import html
import logging
from collections import defaultdict
from typing import TYPE_CHECKING, Any

from .config import BridgeConfig
from .keywords import find_keywords
from .similarity import words
from .store import Suggestion, Ticket

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

# de los tickets que tienen la palabra, cuántos terminaron en ese equipo o tipo
MIN_PRECISION = 0.75

STATUS_BY_GROUP = {"completed": "approved", "cancelled": "rejected"}


def target_exists(config: BridgeConfig, suggestion: Suggestion) -> bool:
    options = config.teams if suggestion.field == "team" else config.categories
    return any(option.key == suggestion.target for option in options)


def _final(ticket: Ticket, field: str) -> str | None:
    return ticket.final_team if field == "team" else ticket.final_category


def _was_corrected(ticket: Ticket, field: str) -> bool:
    decided = ticket.team if field == "team" else ticket.category
    return _final(ticket, field) != decided


def find_candidate(
    tickets: list[Ticket], config: BridgeConfig, known: list[Suggestion], field: str, target: str, min_tickets: int
) -> tuple[str, list[Ticket]] | None:
    """la mejor palabra para proponer y los tickets corregidos que la tienen."""
    learned = [s.word for s in known if (s.field, s.target, s.status) == (field, target, "approved")]
    existing = [k for rule in config.rules if getattr(rule, field) == target for k in rule.keywords]
    answered = {s.word for s in known if (s.field, s.target) == (field, target)}
    corrected: dict[str, list[Ticket]] = defaultdict(list)
    seen: dict[str, int] = defaultdict(int)
    right: dict[str, int] = defaultdict(int)
    for ticket in tickets:
        ends_here = _final(ticket, field) == target
        for word in words(ticket.text):
            seen[word] += 1
            right[word] += ends_here
            # los que ya resuelve una palabra aprendida no necesitan otra
            if ends_here and _was_corrected(ticket, field) and not find_keywords(ticket.text, learned):
                corrected[word].append(ticket)
    options = [
        word
        for word, found in corrected.items()
        if len(found) >= min_tickets
        and right[word] / seen[word] >= MIN_PRECISION
        and word not in answered
        and not find_keywords(word, existing)
    ]
    if not options:
        return None
    # la que aparece en más correcciones; si empatan, la menos común y después la más larga
    best = min(options, key=lambda word: (-len(corrected[word]), seen[word], -len(word), word))
    return best, corrected[best]


# si corrigen a mano el equipo o el tipo de dos tickets con una palabra en común, propone sumarla a las reglas.
# la propuesta es un ticket: pasarlo a done la acepta y cancelarlo la rechaza
def propose(service: TicketService) -> int:
    """crea los tickets con propuestas nuevas; devuelve cuántos creó."""
    settings = service.config.learning
    if settings is None:
        return 0
    created = 0
    with service.learning_lock:
        tickets = service.store.tickets()
        for field in ("team", "category"):
            for target in sorted({_final(t, field) or "" for t in tickets if _was_corrected(t, field)} - {""}):
                known = service.store.suggestions()
                # de a una por destino, para no llenar el tablero de preguntas
                if any((s.field, s.target, s.status) == (field, target, "pending") for s in known):
                    continue
                found = find_candidate(tickets, service.config, known, field, target, settings.min_tickets)
                if found and target_exists(service.config, Suggestion(found[0], field, target, None, "pending")):
                    _create_ticket(service, field, target, *found)
                    created += 1
    return created


def _create_ticket(service: TicketService, field: str, target: str, word: str, examples: list[Ticket]) -> None:
    config, ctx = service.config, service.context()
    label = (config.team(target) if field == "team" else config.category(target)).label
    names = service.plane.list_states(ctx.project_id)
    accept = next((s["name"] for s in names if s["group"] == "completed"), "Done")
    reject = next((s["name"] for s in names if s["group"] == "cancelled"), "Cancelled")
    shown = "".join(f"<li>{service.link(t)}: {html.escape(t.name)}</li>" for t in examples[-5:])
    description = (
        f"<p>Estos tickets tienen la palabra <strong>{html.escape(word)}</strong> y alguien los pasó a "
        f"<strong>{html.escape(label)}</strong>:</p><ul>{shown}</ul>"
        f"<p>Si la agregás, los próximos con esa palabra suman un voto para {html.escape(label)}.</p>"
        f"<ul><li>Para <strong>aceptar</strong>, pasá este ticket a <strong>{html.escape(accept)}</strong>.</li>"
        f"<li>Para <strong>rechazar</strong>, pasalo a <strong>{html.escape(reject)}</strong>.</li>"
        "<li>Si te arrepentís, volvé a abrirlo y deja de aplicarse.</li></ul>"
    )
    reviewer = ctx.user_ids_by_email.get((config.learning.reviewer or "").lower())
    service.store.add_suggestion(word, field, target)
    try:
        item_id = service.create_own_ticket(
            f"¿Agregar la palabra “{word}” a “{label}”?",
            description,
            [reviewer] if reviewer else [],
            priority="low",
        )
    except Exception:
        service.store.delete_suggestion(word, field, target)
        raise
    service.store.update_suggestion(Suggestion(word, field, target, None, "pending"), item_id=item_id)
    logger.info("Suggested word %r for %s=%s", word, field, target)


def on_state_changed(service: TicketService, item: dict[str, Any]) -> bool:
    """si el ticket es una propuesta, la acepta, la rechaza o la deja pendiente según su estado."""
    item_id = str(item["id"])
    suggestion = next((s for s in service.store.suggestions() if s.item_id == item_id), None)
    if suggestion is None:
        return False
    status = STATUS_BY_GROUP.get(service.state_group(item) or "", "pending")
    if status != suggestion.status:
        service.store.update_suggestion(suggestion, status=status)
        logger.info("Word %r for %s=%s is now %s", suggestion.word, suggestion.field, suggestion.target, status)
    return True
