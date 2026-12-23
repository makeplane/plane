# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""SMS and Bale notifications are a plan feature of the workspace that raises them."""

from uuid import uuid4

import pytest

from plane.bgtasks.notification_channel_task import queue_notification_channel_logs
from plane.billing.models import (
    BillingCycle,
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    WorkspaceFeatureFlag,
)
from plane.db.models import (
    NOTIFICATION_CHANNEL_SMS,
    NOTIFICATION_EVENT_MENTION,
    Notification,
    NotificationChannelPreference,
    User,
    UserNotificationChannel,
)

pytestmark = pytest.mark.django_db

CODE = "external_notification_channels"


def _notification(workspace) -> Notification:
    unique = uuid4().hex
    receiver = User.objects.create(
        username=f"channel-{unique}", email=f"channel-{unique}@example.com", mobile_number="00989123456789"
    )
    UserNotificationChannel.objects.create(user=receiver, channel=NOTIFICATION_CHANNEL_SMS, is_enabled=True)
    NotificationChannelPreference.objects.create(
        user=receiver, channel=NOTIFICATION_CHANNEL_SMS, event=NOTIFICATION_EVENT_MENTION, is_enabled=True
    )
    return Notification.objects.create(
        workspace=workspace,
        receiver=receiver,
        entity_name="work item",
        data={"issue": {"event": "mention", "identifier": "PRJ-1", "name": "work item"}},
    )


def _flag(*, active: bool) -> FeatureFlag:
    FeatureFlag.objects.filter(code=CODE).delete()
    return FeatureFlag.objects.create(code=CODE, name="SMS and Bale", is_active=active)


def _plan(workspace) -> Plan:
    plan = Plan.objects.create(code=f"p-{uuid4().hex[:6]}", name="Plan")
    Subscription.objects.create(
        user=workspace.owner,
        workspace=workspace,
        plan=plan,
        status=SubscriptionStatus.ACTIVE,
        seats=1,
        cycle=BillingCycle.MONTHLY,
    )
    return plan


def test_nothing_is_queued_when_the_plan_lacks_the_feature(workspace_factory):
    workspace = workspace_factory(name="no channels")
    _plan(workspace)
    _flag(active=True)

    assert queue_notification_channel_logs([_notification(workspace)]) == 0


def test_queued_while_the_flag_is_inactive(workspace_factory):
    workspace = workspace_factory(name="inactive")
    _plan(workspace)
    _flag(active=False)

    assert queue_notification_channel_logs([_notification(workspace)]) == 1


def test_queued_when_the_plan_grants_the_feature(workspace_factory):
    workspace = workspace_factory(name="granted")
    plan = _plan(workspace)
    flag = _flag(active=True)
    PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": True})
    WorkspaceFeatureFlag.objects.update_or_create(
        workspace=workspace, feature_flag=flag, defaults={"is_enabled": True}
    )

    assert queue_notification_channel_logs([_notification(workspace)]) == 1
