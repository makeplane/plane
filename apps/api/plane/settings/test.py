# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Test Settings"""

import os  # noqa

from .common import *  # noqa

# Off by default so the existing suite keeps its behaviour; Task 11 turns it on from the environment.
WORKSPACE_ACCESS_GATE_ENABLED = os.environ.get("WORKSPACE_ACCESS_GATE_ENABLED", "0") == "1"

DEBUG = True

# Send it in a dummy outbox
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

INSTALLED_APPS.append(  # noqa
    "plane.tests"
)
