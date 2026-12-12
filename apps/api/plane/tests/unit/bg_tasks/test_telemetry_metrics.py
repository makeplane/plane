# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone

from plane.license.bgtasks import telemetry_metrics
from plane.license.models import Instance


@pytest.fixture
def exporters(monkeypatch):
    """Record every exporter the task builds; none of them can reach the network"""
    built = []
    monkeypatch.setattr(telemetry_metrics, "_create_otlp_metric_exporter", lambda: built.append(True))
    Instance.objects.create(
        instance_name="Test Instance",
        instance_id="telemetry-test",
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_telemetry_enabled=True,
    )
    return built


@pytest.mark.unit
@pytest.mark.django_db
def test_nothing_is_sent_without_a_collector_of_our_own(exporters, monkeypatch):
    monkeypatch.delenv("OTLP_ENDPOINT", raising=False)

    telemetry_metrics.push_instance_metrics()

    assert exporters == []


@pytest.mark.unit
@pytest.mark.django_db
def test_a_configured_collector_still_receives_metrics(exporters, monkeypatch):
    monkeypatch.setenv("OTLP_ENDPOINT", "http://collector.invalid:4317")

    telemetry_metrics.push_instance_metrics()

    assert exporters == [True]
