# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A webhook that is off gets no more deliveries, and turning it off sends one email."""

from unittest.mock import patch

import pytest
import requests

from plane.bgtasks import webhook_task
from plane.bgtasks.webhook_task import webhook_send_task
from plane.db.models import Webhook


@pytest.fixture
def webhook(workspace):
    return Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)


@pytest.fixture
def deactivation_email():
    with patch.object(webhook_task.send_webhook_deactivation_email, "delay") as delay:
        yield delay


def _deliver(webhook, retries=0):
    webhook_send_task.apply(
        kwargs={
            "webhook_id": str(webhook.id),
            "slug": webhook.workspace.slug,
            "event": "issue",
            "event_data": {"id": "1"},
            "action": "created",
            "current_site": "http://testserver",
            "activity": None,
        },
        retries=retries,
        throw=True,
    )


@pytest.mark.unit
@pytest.mark.django_db
class TestWebhookDeactivation:
    def test_queued_retry_is_dropped_once_the_webhook_is_inactive(self, webhook, deactivation_email):
        Webhook.objects.filter(pk=webhook.pk).update(is_active=False)

        with patch.object(webhook_task, "pinned_fetch") as fetch:
            _deliver(webhook, retries=2)

        fetch.assert_not_called()
        deactivation_email.assert_not_called()

    def test_many_failing_deliveries_send_one_email(self, webhook, deactivation_email):
        with patch.object(webhook_task, "pinned_fetch", side_effect=requests.ConnectionError("down")):
            for _ in range(5):
                _deliver(webhook, retries=webhook_send_task.max_retries)

        webhook.refresh_from_db()
        assert webhook.is_active is False
        deactivation_email.assert_called_once()

    def test_delivery_that_loses_the_race_sends_no_email(self, webhook, deactivation_email):
        """Another worker deactivates the webhook while this delivery is waiting on the endpoint."""

        def fail_after_other_worker(*args, **kwargs):
            Webhook.objects.filter(pk=webhook.pk).update(is_active=False)
            raise requests.ConnectionError("down")

        with patch.object(webhook_task, "pinned_fetch", side_effect=fail_after_other_worker):
            _deliver(webhook, retries=webhook_send_task.max_retries)

        deactivation_email.assert_not_called()

    def test_webhook_stays_active_when_the_email_cannot_be_queued(self, webhook, deactivation_email):
        deactivation_email.side_effect = ConnectionError("broker down")

        with patch.object(webhook_task, "pinned_fetch", side_effect=requests.ConnectionError("down")):
            with pytest.raises(ConnectionError, match="broker down"):
                _deliver(webhook, retries=webhook_send_task.max_retries)

        webhook.refresh_from_db()
        assert webhook.is_active is True
