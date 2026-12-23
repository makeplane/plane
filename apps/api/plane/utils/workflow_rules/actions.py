# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What a rule does to one work item. Each action returns the line the run history shows."""

# Python imports
import json

# Django imports
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.billing.services.entitlements import external_notification_channels_rejection
from plane.db.models import (
    NOTIFICATION_CHANNEL_BALE,
    NOTIFICATION_CHANNEL_SMS,
    NOTIFICATION_EVENT_WORKFLOW,
    Issue,
    IssueAssignee,
    IssueRelation,
    Notification,
    NotificationChannelLog,
    ProjectMember,
    State,
    User,
    UserNotificationChannel,
    WorkspaceMember,
)
from plane.utils.issue_blocking import blocked_from_group
from plane.utils.notifications import get_provider
from plane.utils.project_roles import MANAGING_ROLES
from plane.utils.state_rollup import open_children_rejection_for_issue

from .catalog import ACTION_COMPLETE_DUPLICATE, ACTION_NOTIFY, TRIGGER_OVERDUE

# The account the engine's changes and messages are signed with. A bot cannot sign in.
SYSTEM_USERNAME = "projia-system"
SYSTEM_NAME = "سیستم"

# the channel names a rule stores, and the ones the delivery log uses
EXTERNAL_CHANNELS = {"sms": NOTIFICATION_CHANNEL_SMS, "bale": NOTIFICATION_CHANNEL_BALE}

CLOSED_GROUPS = ("completed", "cancelled")
WORKSPACE_ADMIN_ROLE = 20


class Skip(Exception):
    """The action has nothing to do here; the reason goes into the history."""


def system_user() -> User:
    user = User.objects.filter(username=SYSTEM_USERNAME).first()
    if user is not None:
        return user
    user, created = User.objects.get_or_create(
        username=SYSTEM_USERNAME,
        defaults={
            "email": "system@projia.invalid",
            "display_name": SYSTEM_NAME,
            "first_name": SYSTEM_NAME,
            "is_bot": True,
            "bot_type": "WORKFLOW",
        },
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    return user


def _issue_label(issue) -> str:
    return f"{issue.project.identifier}-{issue.sequence_id}"


def _duplicates_of(issue_id) -> set:
    pairs = IssueRelation.objects.filter(
        Q(issue_id=issue_id) | Q(related_issue_id=issue_id), relation_type="duplicate"
    ).values_list("issue_id", "related_issue_id")
    return {related if issue == issue_id else issue for issue, related in pairs}


def single_duplicate_partner(issue):
    """The other half of a one to one duplicate pair, or None when it is not one to one."""
    partners = _duplicates_of(issue.pk)
    if len(partners) != 1:
        return None
    partner_id = next(iter(partners))
    if _duplicates_of(partner_id) != {issue.pk}:
        return None
    return Issue.issue_objects.filter(pk=partner_id).select_related("state", "project", "workspace").first()


def complete_duplicate(rule, issue, config) -> str:
    # imported here: the activity module queues the task that reaches this one
    from plane.bgtasks.issue_activities_task import issue_activity

    partner = single_duplicate_partner(issue)
    if partner is None:
        raise Skip("کارِ تکراری در دسترس نیست")
    label = _issue_label(partner)
    if partner.state is not None and partner.state.group in CLOSED_GROUPS:
        raise Skip(f"{label} از قبل بسته است")
    target = State.objects.filter(project_id=partner.project_id, group="completed").order_by("sequence").first()
    if target is None:
        raise Skip(f"پروژهٔ {label} وضعیت «انجام‌شده» ندارد")
    if str(partner.pk) in blocked_from_group([partner.pk], target.group, partner.workspace):
        raise Skip(f"{label} هنوز مسدود است")
    if open_children_rejection_for_issue(partner, target) is not None:
        raise Skip(f"{label} زیرکارِ باز دارد")

    old_state_id = partner.state_id
    partner.state = target
    partner.save(update_fields=["state", "updated_at"])
    issue_activity.delay(
        type="issue.activity.updated",
        requested_data=json.dumps({"state_id": str(target.pk)}),
        current_instance=json.dumps({"state_id": str(old_state_id) if old_state_id else None}),
        issue_id=str(partner.pk),
        actor_id=str(system_user().pk),
        project_id=str(partner.project_id),
        epoch=int(timezone.now().timestamp()),
        subscriber=False,
        notification=True,
        run_rules=False,
    )
    return f"{label} انجام‌شده شد"


def _recipients(issue, recipients) -> list:
    members = ProjectMember.objects.filter(project_id=issue.project_id, is_active=True)
    ids = set()
    if "assignees" in recipients:
        assigned = IssueAssignee.objects.filter(issue_id=issue.pk).values_list("assignee_id", flat=True)
        ids.update(members.filter(member_id__in=assigned).values_list("member_id", flat=True))
    if "project_managers" in recipients:
        ids.update(members.filter(role__in=MANAGING_ROLES).values_list("member_id", flat=True))
    if "workspace_admins" in recipients:
        ids.update(
            WorkspaceMember.objects.filter(
                workspace_id=issue.workspace_id, role=WORKSPACE_ADMIN_ROLE, is_active=True
            ).values_list("member_id", flat=True)
        )
    return list(User.objects.filter(pk__in=ids, is_bot=False, is_active=True))


def _sentence(rule, issue) -> str:
    if rule.trigger == TRIGGER_OVERDUE:
        return f"این کار بیش از {rule.trigger_config['from_hours']} ساعت از موعدش گذشته است"
    return f"وضعیت این کار به «{issue.state.name}» تغییر کرد"


def _payload(issue, text) -> dict:
    return {
        "issue": {
            "id": str(issue.pk),
            "name": issue.name,
            "identifier": issue.project.identifier,
            "sequence_id": issue.sequence_id,
            "state_name": issue.state.name,
            "state_group": issue.state.group,
            "project_id": str(issue.project_id),
            "project_identifier": issue.project.identifier,
            "workspace_slug": issue.workspace.slug,
        },
        "issue_activity": {
            "id": None,
            "verb": "created",
            "field": "workflow",
            "actor": None,
            "new_value": text,
            "old_value": "",
        },
    }


def notify(rule, issue, config) -> str:
    users = _recipients(issue, config["recipients"])
    if not users:
        raise Skip("گیرنده‌ای پیدا نشد")
    text = _sentence(rule, issue)
    data = _payload(issue, text)
    sender = system_user()

    notifications = []
    if "in_app" in config["channels"]:
        notifications = [
            Notification(
                workspace=issue.workspace,
                project=issue.project,
                receiver=user,
                triggered_by=sender,
                sender="in_app:workflow",
                entity_name="issue",
                entity_identifier=issue.pk,
                title=text,
                message_stripped=text,
                data=data,
            )
            for user in users
        ]
        Notification.objects.bulk_create(notifications, batch_size=100)

    # SMS and Bale cost money: only the plan that has them, only the people who switched them on
    external = [EXTERNAL_CHANNELS[channel] for channel in config["channels"] if channel != "in_app"]
    logs = []
    if external and external_notification_channels_rejection(issue.workspace) is None:
        for setting in UserNotificationChannel.objects.filter(
            user__in=users, channel__in=external, is_enabled=True
        ).select_related("user"):
            if not get_provider(setting.channel).get_recipient_address(setting.user):
                continue
            logs.append(
                NotificationChannelLog(
                    workspace=issue.workspace,
                    receiver=setting.user,
                    triggered_by=sender,
                    channel=setting.channel,
                    event=NOTIFICATION_EVENT_WORKFLOW,
                    entity_identifier=issue.pk,
                    entity_name="issue",
                    data={**data, "text": text},
                )
            )
        NotificationChannelLog.objects.bulk_create(logs, batch_size=100)

    if not notifications and not logs:
        raise Skip("هیچ‌کس این کانال را روشن نکرده است")
    reached = {notification.receiver_id for notification in notifications} | {log.receiver_id for log in logs}
    return f"اعلان برای {len(reached)} نفر"


HANDLERS = {ACTION_NOTIFY: notify, ACTION_COMPLETE_DUPLICATE: complete_duplicate}


def execute(action, rule, issue) -> str:
    return HANDLERS[action["type"]](rule, issue, action["config"])
