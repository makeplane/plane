# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for created webhook deduplication and delivery ID stability."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.test import override_settings

from plane.bgtasks import webhook_task
from plane.bgtasks.webhook_task import webhook_activity, webhook_send_task
from plane.db.models import Webhook, WebhookLog

pytestmark = pytest.mark.unit


@pytest.mark.django_db
class TestCreatedWebhookDeduplication:
    @pytest.fixture(autouse=True)
    def isolated_cache(self):
        with override_settings(
            CACHES={
                "default": {
                    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                    "LOCATION": "webhook-created-dedup-test",
                }
            }
        ):
            cache.clear()
            yield
            cache.clear()

    def test_duplicate_created_webhook_activity_only_enqueues_once(self, workspace, create_user):
        webhook = Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)
        issue_id = str(uuid4())

        with (
            mock.patch.object(webhook_task, "get_model_data", return_value={"id": issue_id}),
            mock.patch.object(webhook_task.webhook_send_task, "delay") as send_delay,
        ):
            for _ in range(2):
                webhook_activity(
                    event="issue",
                    verb="created",
                    field=None,
                    old_value=None,
                    new_value=None,
                    actor_id=str(create_user.id),
                    slug=workspace.slug,
                    current_site="https://plane.example.com",
                    event_id=issue_id,
                    old_identifier=None,
                    new_identifier=None,
                )

        assert send_delay.call_count == 1
        assert send_delay.call_args.kwargs["webhook_id"] == webhook.id
        assert send_delay.call_args.kwargs["delivery_id"]

    def test_updated_webhook_activity_is_not_deduplicated(self, workspace, create_user):
        Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)
        issue_id = str(uuid4())

        with (
            mock.patch.object(webhook_task, "get_model_data", return_value={"id": issue_id}),
            mock.patch.object(webhook_task.webhook_send_task, "delay") as send_delay,
        ):
            for _ in range(2):
                webhook_activity(
                    event="issue",
                    verb="updated",
                    field="name",
                    old_value="Before",
                    new_value="After",
                    actor_id=str(create_user.id),
                    slug=workspace.slug,
                    current_site="https://plane.example.com",
                    event_id=issue_id,
                    old_identifier=None,
                    new_identifier=None,
                )

        assert send_delay.call_count == 2

    def test_cache_failure_fails_open_without_dropping_webhook(self, workspace, create_user):
        Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)
        issue_id = str(uuid4())

        with (
            mock.patch.object(webhook_task.cache, "add", side_effect=RuntimeError("redis down")),
            mock.patch.object(webhook_task, "get_model_data", return_value={"id": issue_id}),
            mock.patch.object(webhook_task.webhook_send_task, "delay") as send_delay,
        ):
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )

        assert send_delay.call_count == 1

    def test_webhook_send_task_uses_supplied_delivery_id(self, workspace):
        webhook = Webhook.objects.create(workspace=workspace, url="https://example.com/hook")
        delivery_id = str(uuid4())
        fake_response = mock.MagicMock(status_code=200, headers={"Content-Type": "application/json"})

        with (
            mock.patch.object(webhook_task, "pinned_fetch", return_value=fake_response),
            mock.patch.object(webhook_task, "read_capped_body", return_value=(b'{"ok": true}', False)),
        ):
            webhook_send_task(
                webhook_id=str(webhook.id),
                slug=workspace.slug,
                event="issue",
                event_data={"id": "1"},
                action="created",
                current_site="https://plane.example.com",
                activity=None,
                delivery_id=delivery_id,
            )

        log = WebhookLog.objects.get(webhook=webhook.id)
        assert f"'X-Plane-Delivery': '{delivery_id}'" in log.request_headers

    def test_missing_model_does_not_burn_dedup_slot(self, workspace, create_user):
        Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)
        issue_id = str(uuid4())

        with (
            mock.patch.object(
                webhook_task,
                "get_model_data",
                side_effect=[ObjectDoesNotExist("not visible yet"), {"id": issue_id}, {"id": str(create_user.id)}],
            ),
            mock.patch.object(webhook_task.webhook_send_task, "delay") as send_delay,
        ):
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )

        assert send_delay.call_count == 1

    def test_enqueue_failure_releases_dedup_slot(self, workspace, create_user):
        Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)
        issue_id = str(uuid4())

        with (
            mock.patch.object(webhook_task, "get_model_data", return_value={"id": issue_id}),
            mock.patch.object(
                webhook_task.webhook_send_task,
                "delay",
                side_effect=[RuntimeError("broker down"), None],
            ) as send_delay,
        ):
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )

        assert send_delay.call_count == 2

    def test_fail_open_enqueue_failure_does_not_release_another_claim(self, workspace, create_user):
        webhook = Webhook.objects.create(workspace=workspace, url="https://example.com/hook", issue=True)
        issue_id = str(uuid4())
        key = webhook_task._created_delivery_key(webhook.id, "issue", issue_id)
        cache.set(key, 1, timeout=60)

        with (
            mock.patch.object(webhook_task.cache, "add", side_effect=RuntimeError("redis down")),
            mock.patch.object(webhook_task, "get_model_data", return_value={"id": issue_id}),
            mock.patch.object(
                webhook_task.webhook_send_task, "delay", side_effect=RuntimeError("broker down")
            ) as send_delay,
        ):
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )

        assert send_delay.call_count == 1
        assert cache.get(key) == 1

    def test_multi_webhook_middle_enqueue_failure_continues_remaining_webhooks(self, workspace, create_user):
        w1 = Webhook.objects.create(workspace=workspace, url="https://example.com/hook-1", issue=True)
        w2 = Webhook.objects.create(workspace=workspace, url="https://example.com/hook-2", issue=True)
        w3 = Webhook.objects.create(workspace=workspace, url="https://example.com/hook-3", issue=True)
        issue_id = str(uuid4())

        with (
            mock.patch.object(webhook_task, "get_model_data", return_value={"id": issue_id}),
            mock.patch.object(
                webhook_task.webhook_send_task,
                "delay",
                side_effect=[None, RuntimeError("broker down"), None, None],
            ) as send_delay,
        ):
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )

            attempted_ids = [call.kwargs["webhook_id"] for call in send_delay.call_args_list]
            assert len(attempted_ids) == 3
            assert set(attempted_ids) == {w1.id, w2.id, w3.id}

            first_id, middle_id, last_id = attempted_ids
            assert cache.get(webhook_task._created_delivery_key(first_id, "issue", issue_id)) == 1
            assert cache.get(webhook_task._created_delivery_key(middle_id, "issue", issue_id)) is None
            assert cache.get(webhook_task._created_delivery_key(last_id, "issue", issue_id)) == 1

            # A subsequent dispatch retries only the failed middle webhook.
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(create_user.id),
                slug=workspace.slug,
                current_site="https://plane.example.com",
                event_id=issue_id,
                old_identifier=None,
                new_identifier=None,
            )

        assert send_delay.call_count == 4
        assert send_delay.call_args_list[3].kwargs["webhook_id"] == middle_id
