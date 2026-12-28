# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import patch

import pytest

from plane import signals


def _failing_receiver(sender, **kwargs):
    raise ValueError("receiver failed")


@pytest.fixture
def signal():
    signal = signals.BetterSignal()
    signal.connect(_failing_receiver)
    return signal


@pytest.mark.unit
class TestBetterSignal:
    def test_send_robust_raises_a_receiver_exception_under_pytest(self, signal):
        with pytest.raises(ValueError, match="receiver failed"):
            signal.send_robust(sender=None)

    def test_send_robust_logs_and_returns_a_receiver_exception_outside_tests(self, signal, monkeypatch):
        monkeypatch.setattr(signals, "_in_test_environment", lambda: False)

        with patch.object(signals.logger, "error") as log_error:
            [(receiver, response)] = signal.send_robust(sender=None)

        assert receiver is _failing_receiver
        assert isinstance(response, ValueError)
        assert log_error.call_args.kwargs == {"exc_info": response}
