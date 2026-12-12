# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Members' hourly rates: validation, who may see them, and the cost they put on logged time."""

# Python imports
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import serializers

# Module imports
from plane.billing.services.entitlements import (
    estimate_spend_rejection,
    member_hourly_rate_rejection,
    member_rate_required_rejection,
    multi_currency_rate_rejection,
)
from plane.db.models import IssueWorklog, MemberHourlyRate, ProjectMember, WorkspaceMember
from plane.db.models.estimate import EstimateCurrency
from plane.db.models.project import ROLE

MAX_RATE = Decimal("9999999999999999.99")
CENT = Decimal("0.01")


def parse_rate(data) -> dict:
    """The fields of a rate as sent by a client."""
    try:
        amount = Decimal(str(data.get("amount", "")).strip())
    except InvalidOperation:
        raise serializers.ValidationError({"error": "Hourly rate must be a number"})
    if not amount.is_finite() or amount < 0 or amount > MAX_RATE:
        raise serializers.ValidationError({"error": "Hourly rate is out of range"})
    currency = data.get("currency")
    if currency not in EstimateCurrency.values:
        raise serializers.ValidationError({"error": "Unsupported currency"})
    try:
        effective_from = date.fromisoformat(str(data.get("effective_from", "")))
    except ValueError:
        raise serializers.ValidationError({"error": "A rate needs the date it starts on (YYYY-MM-DD)"})
    return {"amount": amount.quantize(CENT), "currency": currency, "effective_from": effective_from}


def is_workspace_admin(user, workspace) -> bool:
    return WorkspaceMember.objects.filter(
        workspace=workspace, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _administered_projects(user, workspace):
    return ProjectMember.objects.filter(
        workspace=workspace, member=user, role=ROLE.ADMIN.value, is_active=True, project__deleted_at__isnull=True
    ).values_list("project_id", flat=True)


def visible_rate_member_ids(user, workspace) -> set:
    """Whose rates the user may read: everyone's for a workspace admin, otherwise the
    members of the projects they administer."""
    if is_workspace_admin(user, workspace):
        members = WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False)
    else:
        members = ProjectMember.objects.filter(
            project_id__in=_administered_projects(user, workspace), is_active=True, member__is_bot=False
        )
    return set(members.values_list("member_id", flat=True))


def can_see_auto_cost(user, project) -> bool:
    """Whether the user is shown cost worked out from rates.

    An amount over a known number of hours gives the rate away, so only those who may
    read rates see it.
    """
    workspace = project.workspace
    if member_hourly_rate_rejection(workspace) or estimate_spend_rejection(workspace):
        return False
    return (
        is_workspace_admin(user, workspace)
        or _administered_projects(user, workspace).filter(project_id=project.pk).exists()
    )


def _zone(workspace):
    try:
        return ZoneInfo(workspace.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _rate_in_force(history, day, currency, multi_currency):
    """The rate of ``currency`` that prices a day, from a member's rates listed newest first.

    With several currencies each has its own history. Without, the newest rate ends the
    ones before it, whatever their currency.
    """
    started = [rate for rate in history if rate.effective_from <= day]
    if not multi_currency and started:
        started = [rate for rate in started if rate.effective_from == started[0].effective_from]
    return next((rate for rate in started if rate.currency == currency), None)


def requires_member_rate(workspace) -> bool:
    """Whether joining a project takes an hourly rate in its currency."""
    return member_hourly_rate_rejection(workspace) is None and member_rate_required_rejection(workspace) is None


def today_in(workspace) -> date:
    return datetime.now(_zone(workspace)).date()


def members_without_rate(workspace, member_ids, currency) -> list:
    """Which of these members have no rate of ``currency`` in force today."""
    history = defaultdict(list)
    for rate in MemberHourlyRate.objects.filter(workspace=workspace, member_id__in=member_ids).order_by(
        "-effective_from"
    ):
        history[str(rate.member_id)].append(rate)
    today = today_in(workspace)
    multi_currency = multi_currency_rate_rejection(workspace) is None
    return [
        member_id
        for member_id in member_ids
        if _rate_in_force(history[member_id], today, currency, multi_currency) is None
    ]


def set_member_rate(workspace, member_id, fields):
    """Store the rate that starts on a day, replacing the one of that currency already starting then.

    Returns the rate and whether it is a new one.
    """
    fields = dict(fields)
    day, currency = fields.pop("effective_from"), fields.pop("currency")
    with transaction.atomic():
        if multi_currency_rate_rejection(workspace) is not None:
            # a member holds one rate at a time: what else starts that day is replaced
            MemberHourlyRate.objects.filter(workspace=workspace, member_id=member_id, effective_from=day).exclude(
                currency=currency
            ).delete()
        return MemberHourlyRate.objects.update_or_create(
            workspace=workspace,
            member_id=member_id,
            currency=currency,
            effective_from=day,
            defaults=fields,
        )


def auto_cost_spend(estimate, workspace, issue_ids) -> dict:
    """Cost of the finished time logs of each work item, in the unit of the cost estimate.

    Each log is priced with the rate its user had, in the estimate's currency, on the day it
    started. Time without such a rate is reported in ``uncovered_seconds`` rather
    than guessed at. Work items without logged time are left out; ``amount`` is None when
    none of their time could be priced.

    A workspace without any rate does not price time at all, so nothing is reported.
    """
    if not MemberHourlyRate.objects.filter(workspace=workspace).exists():
        return {}
    logs = list(
        IssueWorklog.objects.filter(
            issue_id__in=issue_ids,
            deleted_at__isnull=True,
            is_running=False,
            is_paused=False,
            duration_seconds__gt=0,
        ).values_list("issue_id", "user_id", "start_time", "created_at", "duration_seconds")
    )
    if not logs:
        return {}

    history = defaultdict(list)
    for rate in MemberHourlyRate.objects.filter(
        workspace=workspace, member_id__in={log[1] for log in logs}
    ).order_by("-effective_from"):
        history[rate.member_id].append(rate)

    zone = _zone(workspace)
    multi_currency = multi_currency_rate_rejection(workspace) is None
    totals = {}
    for issue_id, user_id, start_time, created_at, seconds in logs:
        day = (start_time or created_at).astimezone(zone).date()
        rate = _rate_in_force(history[user_id], day, estimate.currency, multi_currency)
        total = totals.setdefault(issue_id, {"amount": None, "uncovered_seconds": 0})
        if rate is None:
            total["uncovered_seconds"] += seconds
            continue
        total["amount"] = (total["amount"] or Decimal("0")) + rate.amount * seconds / 3600

    for total in totals.values():
        if total["amount"] is not None:
            total["amount"] = total["amount"].quantize(CENT)
    return totals
