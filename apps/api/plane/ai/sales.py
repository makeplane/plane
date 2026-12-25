# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Selling within what the platform really has.

"Sold" is the share of every workspace with a running paid subscription, plus what is left in
bought packs (counted against the week). The instance admin picks the rule that refuses a new
sale; renewing what a workspace already has is never refused."""

# Python imports
import logging
import zoneinfo
from datetime import timedelta

# Django imports
from django.db.models import Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

# Module imports
from plane.ai import quota
from plane.billing.models import Plan, PlanFeatureFlag, Subscription, SubscriptionStatus
from plane.db.models import AIPackPurchase, AIUsage, AIWorkspaceQuota

logger = logging.getLogger("plane.api")

CLOSED = "فروش تازه فعلاً بسته است، چون ظرفیت هوش مصنوعی سامانه پر است."


def plan_share(plan, config) -> dict:
    grants = {
        grant.feature_flag.code: grant
        for grant in PlanFeatureFlag.objects.filter(
            plan=plan, feature_flag__code__in=quota.FLAGS.values()
        ).select_related("feature_flag")
    }
    share = {}
    for window, code in quota.FLAGS.items():
        grant = grants.get(code)
        if grant is not None and not grant.is_enabled:
            share[window] = 0
        elif grant is not None and grant.limit_value is not None:
            share[window] = grant.limit_value
        else:
            share[window] = getattr(config, f"default_{window}")
    return share


def _running():
    now = timezone.now()
    return (
        Subscription.objects.filter(status=SubscriptionStatus.ACTIVE, workspace__isnull=False)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        .exclude(plan__code="free")
        .select_related("plan")
    )


def sold(config=None) -> dict:
    config = config or quota.quota_settings()
    own = {row.workspace_id: row for row in AIWorkspaceQuota.objects.all()}
    plans, shares = {}, {}
    for subscription in _running():
        share = plans.setdefault(subscription.plan_id, plan_share(subscription.plan, config))
        row = own.get(subscription.workspace_id)
        shares[subscription.workspace_id] = {
            w: share[w] if getattr(row, f"tokens_{w}", None) is None else getattr(row, f"tokens_{w}")
            for w in quota.WINDOWS
        }
    total = {w: sum(share[w] for share in shares.values()) for w in quota.WINDOWS}
    live = Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
    total["weekly"] += AIPackPurchase.objects.filter(live).aggregate(left=Sum("remaining", default=0))["left"]
    return total


def peak(config=None) -> dict:
    """The busiest day, and the last seven days, of the last ``usage_days``."""
    config = config or quota.quota_settings()
    now = timezone.now()
    zone = zoneinfo.ZoneInfo(config.timezone)
    days = (
        AIUsage.objects.filter(created_at__gte=now - timedelta(days=config.usage_days))
        .values(day=TruncDate("created_at", tzinfo=zone))
        .annotate(total=Sum("tokens"))
    )
    week = AIUsage.objects.filter(created_at__gte=now - timedelta(days=7)).aggregate(total=Sum("tokens", default=0))
    return {"daily": max((row["total"] for row in days), default=0), "weekly": week["total"]}


def rejection(policy: str, additional: dict, config=None) -> str | None:
    """Why selling ``additional`` tokens a window is refused under ``policy``, or None."""
    config = config or quota.quota_settings()
    if policy == "stopped":
        return "فروش تازه توسط مدیر سامانه متوقف شده است."
    capacity = quota.instance_limits(config)
    windows = [w for w in quota.WINDOWS if capacity[w] is not None and additional.get(w, 0) > 0]
    if not windows:
        return None

    if policy == "usage":
        busiest = peak(config)
        full = [w for w in windows if w in busiest and busiest[w] * 100 > capacity[w] * config.usage_percent]
        return CLOSED if full else None

    total = sold(config)
    for window in windows:
        after = total[window] + additional[window]
        if after * 100 > capacity[window] * config.alert_percent:
            logger.warning("ai sales: %s sold %s of a capacity of %s", window, after, capacity[window])
        if policy == "strict" and after > capacity[window]:
            return CLOSED
        if policy == "factor" and after > capacity[window] * config.sales_factor:
            return CLOSED
    return None


def pack_rejection(pack) -> str | None:
    config = quota.quota_settings()
    return rejection(config.pack_policy, {"weekly": pack.tokens}, config)


def plan_rejection(workspace, plan_code: str) -> str | None:
    """Only what a purchase adds is judged: a renewal or a downgrade adds nothing."""
    plan = Plan.objects.filter(code=plan_code).first()
    if plan is None or plan.code == "free":
        return None
    config = quota.quota_settings()
    current = _running().filter(workspace=workspace).order_by("-created_at").first() if workspace else None
    if current is not None and current.plan_id == plan.id:
        return None
    new = plan_share(plan, config)
    old = plan_share(current.plan, config) if current else dict.fromkeys(quota.WINDOWS, 0)
    return rejection(config.plan_policy, {w: new[w] - old[w] for w in quota.WINDOWS}, config)


def alerts(config=None) -> list:
    """The windows whose sold tokens have passed the alert line."""
    config = config or quota.quota_settings()
    capacity, total = quota.instance_limits(config), sold(config)
    return [
        w for w in quota.WINDOWS if capacity[w] is not None and total[w] * 100 > capacity[w] * config.alert_percent
    ]
