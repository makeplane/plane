# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from functools import partial
from unittest.mock import patch

import pytest

from plane.core import signals


def _failing_receiver(sender, **kwargs):
    raise ValueError("receiver failed")


# A partial has no __qualname__, which Django's own failure logging reads
@pytest.fixture(params=[_failing_receiver, partial(_failing_receiver)], ids=["function", "partial"])
def failing_receiver(request):
    return request.param


@pytest.fixture
def signal(failing_receiver):
    signal = signals.BetterSignal()
    signal.connect(failing_receiver, weak=False)
    return signal


@pytest.mark.unit
class TestBetterSignal:
    def test_send_robust_raises_a_receiver_exception_under_pytest(self, signal):
        with pytest.raises(ValueError, match="receiver failed"):
            signal.send_robust(sender=None)

    def test_send_robust_logs_and_returns_a_receiver_exception_outside_tests(
        self, signal, failing_receiver, monkeypatch
    ):
        monkeypatch.setattr(signals, "_in_test_environment", lambda: False)

        with patch.object(signals.logger, "error") as log_error:
            [(receiver, response)] = signal.send_robust(sender=None)

        assert receiver is failing_receiver
        assert isinstance(response, ValueError)
        assert log_error.call_args.kwargs == {"exc_info": response}
