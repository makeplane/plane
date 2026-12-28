# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plane domain signals: business and lifecycle events.

A business function sends one at the moment the event happens, with
``signal.send_robust(...)`` so a receiver can never break the flow that sent
it. Any app may connect receivers: put them in a ``receivers.py`` and import it
from the app's ``AppConfig.ready()``, as ``plane.app`` does.

Sender and kwargs contract (documented, not enforced):
    workspace_created(workspace, user)
        Sent by the app's workspace-create endpoint once the workspace and its
        owner membership exist. Not sent for a workspace an instance admin
        creates in god-mode or for the ``create_dummy_data`` command: neither
        gets demo content, which is what the only receiver queues.
"""

# Python imports
import logging
import sys

# Django imports
from django.dispatch import Signal

logger = logging.getLogger("plane.exception")


def _in_test_environment():
    # pytest is never imported in production, unlike unittest, which libraries
    # pull in through unittest.mock.
    return "pytest" in sys.modules


class BetterSignal(Signal):
    """``Signal`` for domain events (after Sentry's ``BetterSignal``).

    ``send_robust`` returns a receiver's exception instead of raising it, so a
    failing receiver cannot break the flow that sent the signal. The exception
    is logged here: Django logs it to ``django.dispatch``, which the LOGGING
    settings disable. Under pytest it is raised instead, so a broken receiver
    fails its test.
    """

    def send_robust(self, sender, **named):
        responses = super().send_robust(sender=sender, **named)
        for receiver, response in responses:
            if isinstance(response, Exception):
                if _in_test_environment():
                    raise response
                logger.error("Error calling %s for a domain signal", receiver.__qualname__, exc_info=response)
        return responses


workspace_created = BetterSignal()
