# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import socket
import time

import pytest

from plane.utils import live_access


@pytest.mark.unit
# redis-py lets options in the URL win over keyword arguments
@pytest.mark.parametrize("options", ["", "?socket_timeout=60&socket_connect_timeout=60"])
def test_refresh_gives_up_on_a_redis_that_accepts_but_never_answers(settings, monkeypatch, options):
    monkeypatch.setattr(live_access, "PUBLISH_TIMEOUT", 0.2)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        settings.REDIS_URL = f"redis://127.0.0.1:{silent.getsockname()[1]}/0{options}"
        settings.REDIS_SSL = False
        started = time.monotonic()

        live_access.refresh_live_page_access("11111111-1111-4111-8111-111111111111")

    assert time.monotonic() - started < 2
