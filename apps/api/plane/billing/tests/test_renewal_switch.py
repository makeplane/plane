# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The renewal reminder as a ready workflow rule: it can be switched off and its channels chosen."""

from datetime import timedelta

import pytest

from plane.billing.models import Invoice, RenewalNotice
from plane.billing.services import renewal
from plane.billing.tests.conftest import force_instance_admin_login
from plane.db.models import Notification

from .test_renewal_notices import TODAY, admins, plan, subscribe, workspace  # noqa: F401

URL = "/api/billing/admin/renewal-notifications/"


@pytest.fixture
def sent(monkeypatch):
    """Which external senders were called."""
    calls = []
    for name in ("sms", "bale", "email"):
        monkeypatch.setattr(renewal, f"_send_{name}_reminder", lambda *args, name=name: calls.append(name))
    return calls


def _due(target, chosen):
    subscribe(target, chosen, ends_on=TODAY + timedelta(days=7))
    return renewal.send_due_renewal_notices(today=TODAY)


def _configure(**fields):
    schedule = renewal.get_schedule()
    for key, value in fields.items():
        setattr(schedule, key, value)
    schedule.save()


def test_every_channel_is_on_by_default(workspace, plan, admins, sent):  # noqa: F811
    assert _due(workspace, plan) == 1

    assert sorted(set(sent)) == ["bale", "email", "sms"]
    assert Notification.objects.filter(entity_name="billing_subscription").count() == 2


def test_switched_off_it_sends_and_invoices_nothing(workspace, plan, admins, sent):  # noqa: F811
    _configure(is_enabled=False)

    assert _due(workspace, plan) == 0

    assert sent == []
    assert not Notification.objects.exists()
    assert not RenewalNotice.objects.exists()
    assert not Invoice.objects.exists()


def test_only_the_chosen_channels_are_used(workspace, plan, admins, sent):  # noqa: F811
    _configure(channels=["sms"])

    _due(workspace, plan)

    assert set(sent) == {"sms"}
    assert not Notification.objects.exists()


def test_in_app_alone(workspace, plan, admins, sent):  # noqa: F811
    _configure(channels=["in_app"])

    _due(workspace, plan)

    assert sent == []
    assert Notification.objects.count() == 2


@pytest.fixture
def admin_client(client, instance_admin):
    force_instance_admin_login(client, instance_admin)
    return client


def test_the_switch_and_channels_are_saved(admin_client):
    first = admin_client.get(URL)
    assert (first.data["is_enabled"], first.data["channels"]) == (True, ["in_app", "sms", "bale", "email"])

    saved = admin_client.patch(URL, {"is_enabled": False, "channels": ["email", "sms"]}, format="json")

    assert saved.status_code == 200, saved.data
    assert (saved.data["is_enabled"], saved.data["channels"]) == (False, ["sms", "email"])
    assert saved.data["days_before"] == [7, 3, 1]


@pytest.mark.parametrize("channels", [[], ["pigeon"], "sms"])
def test_unusable_channels_are_refused(admin_client, channels):
    response = admin_client.patch(URL, {"channels": channels}, format="json")

    assert response.status_code == 400
