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

from . import daily, learning, recurring, reminders, report

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

CHECK_SECONDS = 300


# la revisión de cada 5 minutos: alertas, resúmenes y lo que dependa del tiempo.
# también levanta lo que se haya perdido mientras el servicio estaba apagado
def tick(service: TicketService) -> None:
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
        except Exception:
            # si una falla, las otras siguen
            logger.exception("Scheduled check '%s' failed", name)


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
