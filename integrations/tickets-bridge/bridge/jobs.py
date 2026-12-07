# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""el reloj del servicio: cada unos minutos revisa lo que no depende de un aviso de plane.

para hacer una revisión ahora, sin esperar:

    python -m bridge.jobs
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING

import httpx

from . import daily, learning, recurring, reminders, report
from .plane_client import PlaneError

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

CHECK_SECONDS = 300
# en la base propia: cuántas revisiones seguidas fallaron y si ya se avisó
FAILURES_KEY = "health_failures"
ALERTED_KEY = "health_alerted"
# cómo se llama cada revisión en el aviso al admin
CHECK_NAMES = {
    "reminders": "alertas de olvidados",
    "waiting": "esperando al cliente",
    "learning": "aprender palabras",
    "report": "resumen semanal",
    "recurring": "tickets que se repiten",
    "daily": "tickets de hoy",
}


# la revisión de cada 5 minutos: alertas, resúmenes y lo que dependa del tiempo.
# también levanta lo que se haya perdido mientras el servicio estaba apagado
def tick(service: TicketService) -> None:
    failed: list[str] = []
    try:
        _run_checks(service, failed)
    except Exception as exc:
        # sin plane no se puede revisar nada: se cuenta como falla y se reintenta en la próxima
        logger.exception("Scheduled checks skipped, will retry")
        failed.append(_reason(exc))
    _health(service, failed)


def _run_checks(service: TicketService, failed: list[str]) -> None:
    items = service.plane.list_work_items(service.context().project_id)
    # por si se perdió algún aviso, por ejemplo porque el servicio estaba apagado
    for item in items:
        service.track_state(item)
        service.clear_alerts(item)
        learning.on_state_changed(service, item)
    service.forget_missing({str(item["id"]) for item in items})
    for name, check in (
        ("reminders", lambda: reminders.check(service, items)),
        ("waiting", lambda: reminders.check_waiting(service, items)),
        ("learning", lambda: learning.propose(service)),
        ("report", lambda: report.check(service)),
        ("recurring", lambda: recurring.check(service, items)),
        ("daily", lambda: daily.check(service, items)),
    ):
        try:
            check()
        except Exception as exc:
            # si una falla, las otras siguen
            logger.exception("Scheduled check '%s' failed", name)
            failed.append(f"{CHECK_NAMES.get(name, name)}: {_reason(exc)}")


def _reason(exc: Exception) -> str:
    """qué pasó, en pocas palabras y sin datos de la conexión (la dirección puede tener claves)."""
    if isinstance(exc, PlaneError):
        return f"Plane respondió {exc.status_code}"
    if isinstance(exc, httpx.HTTPError):
        return "no pude hablar con Plane"
    return type(exc).__name__


# aviso al admin si algo se cae: después de varias revisiones seguidas con fallas, una sola vez,
# y otro aviso cuando vuelve a andar
def _health(service: TicketService, failed: list[str]) -> None:
    settings, store = service.config.health, service.store
    if settings is None:
        return
    if not failed:
        if store.get(ALERTED_KEY):
            _tell_admins(service, "✅ Tickets: volvió a andar.")
        store.delete(FAILURES_KEY)
        store.delete(ALERTED_KEY)
        return
    count = int(store.get(FAILURES_KEY) or 0) + 1
    store.set(FAILURES_KEY, str(count))
    if count >= settings.after_failures and not store.get(ALERTED_KEY):
        minutes = count * CHECK_SECONDS // 60
        reasons = "\n".join(f"• {reason}" for reason in dict.fromkeys(failed))
        _tell_admins(
            service, f"⚠️ Tickets: algo no anda hace {minutes} minutos.\n{reasons}\n\nMirá los logs del servicio."
        )
        store.set(ALERTED_KEY, "1")


def _tell_admins(service: TicketService, text: str) -> None:
    """los chats salen de config.yaml y no de plane: tiene que llegar aunque plane esté caído."""
    settings = service.config.health
    emails = {email.lower() for email in settings.notify} if settings else set()
    chats = [
        member.telegram_chat_id
        for team in service.config.teams
        for member in team.members
        if member.telegram_chat_id and member.email.lower() in emails
    ]
    # sin chat privado de nadie, va al chat general
    service.notifier.send(text, list(dict.fromkeys(chats)))


def run_forever(get_service: Callable[[], TicketService], stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            tick(get_service())
        except Exception:
            logger.exception("Scheduled checks skipped, will retry")
        stop.wait(CHECK_SECONDS)


if __name__ == "__main__":
    from .app import build_service
    from .config import Settings

    tick(build_service(Settings.from_env()))
    print("Revisión hecha.")
