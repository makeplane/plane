# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The single place where workspace plan access is decided.

Plans are workspace entitlements even though a user pays for them, so every
question of the form "what may this workspace do and how many people may join
it" is answered here and never duplicated in a view.
"""

# Python imports
from typing import Any, Dict, List, Optional, Tuple

# Django imports
from django.db.models import F, Q
from django.utils import timezone

# Module imports
from plane.billing.models import (
    LIMIT_TYPE_NUMBER,
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    WorkspaceFeatureFlag,
    started_q,
)
from plane.db.models import Project, WorkspaceMember, WorkspaceMemberInvite
from plane.license.utils.instance_value import get_workspace_free_seat_limit
from plane.billing.services.access import gate_enabled, is_in_trial

FREE_PLAN_CODE = "free"
WORKSPACE_ADMIN_ROLE = 20

SEAT_LIMIT_REACHED_CODE = "seat_limit_reached"
FEATURE_NOT_IN_PLAN_CODE = "feature_not_in_plan"
FEATURE_LIMIT_REACHED_CODE = "feature_limit_reached"
FEATURE_LIMIT_UNSET_CODE = "feature_limit_unset"

# The code of the first capability gated by a flag. The catalogue row is created
# by a migration and ships INACTIVE on purpose: an instance that has never
# configured it keeps creating projects exactly as before, and an operator turns
# the gate on by activating the row and granting it to a plan.
PROJECT_LIMIT_FLAG_CODE = "projects"
TASK_BLOCKING_FLAG_CODE = "task_blocking"
PAGES_FLAG_CODE = "pages"
ESTIMATE_TIME_FLAG_CODE = "estimate_time"
ESTIMATE_COST_FLAG_CODE = "estimate_cost"
MULTIPLE_ESTIMATES_FLAG_CODE = "multiple_estimates"
ESTIMATE_SPEND_FLAG_CODE = "estimate_spend"
MODULE_HIERARCHY_FLAG_CODE = "module_hierarchy"
PROJECT_MINDMAP_FLAG_CODE = "project_mindmap"
TIME_ALLOCATION_FLAG_CODE = "time_allocation"
PROJECT_REPORT_FLAG_CODE = "project_report"
PROJECT_REPORT_WORK_ITEMS_FLAG_CODE = "project_report_work_items"
WORK_ITEM_PROGRESS_FLAG_CODE = "work_item_progress"
ESTIMATE_ROLLUP_FLAG_CODE = "estimate_rollup"
STATE_ROLLUP_FLAG_CODE = "auto_state_rollup"
RUNNING_TIMER_INDICATOR_FLAG_CODE = "running_timer_indicator"
MEMBER_HOURLY_RATE_FLAG_CODE = "member_hourly_rate"
MULTI_CURRENCY_RATE_FLAG_CODE = "multi_currency_hourly_rate"
MEMBER_RATE_REQUIRED_FLAG_CODE = "member_rate_required"
WORK_ITEM_LOG_FLAG_CODE = "work_item_log"
EDITOR_REFERENCES_FLAG_CODE = "editor_references"
CHAT_FLAG_CODE = "chat"
EDITOR_REFERENCES_NOT_IN_PLAN_MESSAGE = "ارجاع سریع در کامنت‌ها (! و #) در پلن این ورک‌اسپیس فعال نیست."
WORK_ITEM_LOG_NOT_IN_PLAN_MESSAGE = "گزارش سوابق تسک (Log) در پلن این ورک‌اسپیس فعال نیست."
MEMBER_HOURLY_RATE_NOT_IN_PLAN_MESSAGE = "تعیین نرخ ساعتی اعضا در پلن این ورک‌اسپیس فعال نیست."
RUNNING_TIMER_INDICATOR_NOT_IN_PLAN_MESSAGE = "نمایش تایمرهای فعال روی تسک‌ها در پلن این ورک‌اسپیس فعال نیست."
MODULE_HIERARCHY_NOT_IN_PLAN_MESSAGE = "ساختار درختی ماژول‌ها (اپیک/استوری/فیچر) در پلن این ورک‌اسپیس فعال نیست."
PROJECT_MINDMAP_NOT_IN_PLAN_MESSAGE = "نقشه‌ی ذهنی پروژه در پلن این ورک‌اسپیس فعال نیست."
TIME_ALLOCATION_NOT_IN_PLAN_MESSAGE = "زمان تخصیصی اعضا به پروژه در پلن این ورک‌اسپیس فعال نیست."
PROJECT_REPORT_NOT_IN_PLAN_MESSAGE = "گزارش پیشرفت ماژول‌های پروژه در پلن این ورک‌اسپیس فعال نیست."
PROJECT_REPORT_WORK_ITEMS_NOT_IN_PLAN_MESSAGE = "گزارش بر اساس تعداد آیتم‌های کاری در پلن این ورک‌اسپیس فعال نیست."
WORK_ITEM_PROGRESS_NOT_IN_PLAN_MESSAGE = "پیشرفت تسک در پلن این ورک‌اسپیس فعال نیست."
ESTIMATE_SPEND_NOT_IN_PLAN_MESSAGE = "ثبت مقدار مصرف‌شده (Spend) در پلن این ورک‌اسپیس فعال نیست."
MULTIPLE_ESTIMATES_NOT_IN_PLAN_MESSAGE = "داشتن چند سیستم تخمین در یک پروژه در پلن این ورک‌اسپیس فعال نیست."
ESTIMATE_TYPE_NOT_IN_PLAN_MESSAGE = "این نوع تخمین در پلن این ورک‌اسپیس فعال نیست."
WORK_ITEM_SECTIONS_FLAG_CODE = "work_item_extra_sections"
WORK_ITEM_SECTIONS_NOT_IN_PLAN_MESSAGE = "بخش‌های توضیحات فنی و دستورالعمل Agent در پلن این ورک‌اسپیس فعال نیست."
TEAMS_FLAG_CODE = "teams"
PROJECT_CURRENCY_FLAG_CODE = "project_currency"
PROJECT_MANAGER_ROLE_FLAG_CODE = "project_manager_role"
ROLE_ACCESS_MATRIX_FLAG_CODE = "role_access_matrix"
PROJECT_CURRENCY_NOT_IN_PLAN_MESSAGE = "تعیین واحد پول پروژه در پلن این ورک‌اسپیس فعال نیست."
TEAM_DASHBOARD_FLAG_CODE = "team_dashboard"
TEAM_DASHBOARD_NOT_IN_PLAN_MESSAGE = "داشبورد تیم‌ها در پلن این ورک‌اسپیس فعال نیست."
PROJECT_DASHBOARD_FLAG_CODE = "project_dashboard"
ESTIMATE_ACCURACY_FLAG_CODE = "estimate_accuracy"
COMPANY_DASHBOARD_FLAG_CODE = "company_dashboard"
COMPANY_DASHBOARD_NOT_IN_PLAN_MESSAGE = "داشبورد شرکت در پلن این ورک‌اسپیس فعال نیست."
COMPANY_DASHBOARD_COST_FLAG_CODE = "company_dashboard_cost"
COMPANY_DASHBOARD_CAPACITY_FLAG_CODE = "company_dashboard_capacity"
ESTIMATE_ACCURACY_NOT_IN_PLAN_MESSAGE = "دقت برآورد در پلن این ورک‌اسپیس فعال نیست."
PROJECT_DASHBOARD_NOT_IN_PLAN_MESSAGE = "داشبورد پروژه در پلن این ورک‌اسپیس فعال نیست."
TEAMS_NOT_IN_PLAN_MESSAGE = "تیم‌ها و نقش‌ها در پلن این ورک‌اسپیس فعال نیست."
AI_FEATURES_FLAG_CODE = "ai_features"
CYCLES_FLAG_CODE = "cycles"
MODULES_FLAG_CODE = "modules"
ANALYTICS_FLAG_CODE = "analytics"
VIEWS_FLAG_CODE = "views"
ESTIMATES_FLAG_CODE = "estimates"
INTAKE_FLAG_CODE = "intake"
WEBHOOKS_FLAG_CODE = "webhooks"
TIME_TRACKING_FLAG_CODE = "time_tracking"
EXTERNAL_NOTIFICATION_CHANNELS_FLAG_CODE = "external_notification_channels"
WORKFLOW_ENGINE_FLAG_CODE = "workflow_engine"

SEAT_LIMIT_REACHED_MESSAGE = "سقف صندلی این پلن تکمیل است. برای افزودن عضو بیشتر باید پلن ورک‌اسپیس را ارتقا دهید."
SEAT_LIMIT_REACHED_PROJECT_MESSAGE = (
    "سقف صندلی این پلن تکمیل است و دعوت این پروژه پذیرفته نمی‌شود. برای پذیرش آن باید پلن ورک‌اسپیس را ارتقا دهید."
)
FEATURE_NOT_IN_PLAN_MESSAGE = "این قابلیت در پلن فعلی ورک‌اسپیس شما فعال نیست."
TASK_BLOCKING_NOT_IN_PLAN_MESSAGE = "قابلیت مسدودسازی و وابستگی تسک‌ها در پلن فعلی این ورک‌اسپیس فعال نیست."
PAGES_NOT_IN_PLAN_MESSAGE = "قابلیت اسناد و مستندات (Pages) در پلن فعلی این ورک‌اسپیس فعال نیست."
AI_FEATURES_NOT_IN_PLAN_MESSAGE = "امکانات هوش مصنوعی در پلن فعلی این ورک‌اسپیس فعال نیست."
TIME_TRACKING_NOT_IN_PLAN_MESSAGE = "قابلیت ثبت و مدیریت زمان در پلن فعلی این ورک‌اسپیس فعال نیست."
FEATURE_LIMIT_UNSET_MESSAGE = "حد این قابلیت در پلن فعلی تعیین نشده است."
FEATURE_LIMIT_REACHED_TEMPLATE = (
    "سقف «{unit}» این پلن تکمیل است ({used} از {limit}). برای افزودن مورد بیشتر باید پلن ورک‌اسپیس را ارتقا دهید."
)
FEATURE_LIMIT_REACHED_NO_UNIT_TEMPLATE = (
    "سقف این قابلیت در پلن فعلی تکمیل است ({used} از {limit}). برای افزودن مورد بیشتر باید پلن ورک‌اسپیس را ارتقا دهید."
)
FEATURE_UNKNOWN_MESSAGE = "قابلیت درخواستی وجود ندارد."


def _unexpired_subscriptions():
    """Subscriptions that still have time to run, including queued ones that have not begun."""
    now = timezone.now()
    return Subscription.objects.filter(status=SubscriptionStatus.ACTIVE).filter(
        Q(ends_at__isnull=True) | Q(ends_at__gt=now)
    )


def _active_subscriptions():
    """Subscriptions that are active right now, never expired."""
    return _unexpired_subscriptions().filter(started_q())


def _most_recent(subscriptions):
    """Pick one subscription deterministically: latest end date, then newest.

    A subscription without an end date never expires, so it is the strongest
    match and is sorted first. The id breaks any remaining tie so repeated
    calls can never return different rows.
    """
    return (
        subscriptions.select_related("plan").order_by(F("ends_at").desc(nulls_first=True), "-created_at", "-id").first()
    )


def resolve_workspace_subscription(workspace) -> Optional[Subscription]:
    """Return the running subscription that entitles ``workspace``, or None.

    The order is a fixed priority list: a subscription bought for this very
    workspace wins, then the owner's own paid subscription, then the same for a
    workspace admin.
    """
    if workspace is None:
        return None

    subscription = _most_recent(_active_subscriptions().filter(workspace=workspace))
    if subscription is not None:
        return subscription

    subscription = _most_recent(
        _active_subscriptions().filter(user_id=workspace.owner_id).exclude(plan__code=FREE_PLAN_CODE)
    )
    if subscription is not None:
        return subscription

    admin_ids = WorkspaceMember.objects.filter(
        workspace=workspace, role__gte=WORKSPACE_ADMIN_ROLE, is_active=True
    ).values_list("member_id", flat=True)
    return _most_recent(_active_subscriptions().filter(user_id__in=list(admin_ids)).exclude(plan__code=FREE_PLAN_CODE))


def resolve_workspace_plan(workspace) -> Optional[Plan]:
    """Return the plan that currently entitles ``workspace``, or None.

    The plan of ``resolve_workspace_subscription``, then the free plan row, and
    finally nothing at all so that an instance without plans is never locked down.
    """
    if workspace is None:
        return None

    subscription = resolve_workspace_subscription(workspace)
    if subscription is not None:
        return subscription.plan

    return Plan.objects.filter(code=FREE_PLAN_CODE, is_active=True).first()


def current_workspace_subscription(workspace):
    """The live subscription bound to ``workspace`` that sets its plan, or None."""
    return _most_recent(_active_subscriptions().filter(workspace=workspace))


WORKSPACE_STATE_TRIAL = "trial"
WORKSPACE_STATE_PAID = "paid"
WORKSPACE_STATE_FREE = "free"
WORKSPACE_STATE_LOCKED = "locked"


def has_ever_paid(workspace) -> bool:
    """True when the workspace, its owner, or one of its admins has any paid (non-free) subscription.

    Admins are counted the same way ``resolve_workspace_plan`` counts them, so a subscription that
    made the workspace paid can never leave it ``locked`` instead of ``free`` when it ends.
    """
    admin_ids = WorkspaceMember.objects.filter(
        workspace=workspace, role__gte=WORKSPACE_ADMIN_ROLE, is_active=True
    ).values_list("member_id", flat=True)
    return (
        Subscription.objects.filter(
            Q(workspace=workspace) | Q(user_id=workspace.owner_id) | Q(user_id__in=list(admin_ids))
        )
        .exclude(plan__code=FREE_PLAN_CODE)
        .exists()
    )


def workspace_access_state(workspace) -> str:
    """trial, paid, free or locked. Checked in this order, see the access gate design.

    With the gate off every workspace reports paid, so nothing is refused.
    """
    if not gate_enabled():
        return WORKSPACE_STATE_PAID
    if is_in_trial(workspace):
        return WORKSPACE_STATE_TRIAL
    plan = resolve_workspace_plan(workspace)
    if plan is not None and plan.code != FREE_PLAN_CODE:
        return WORKSPACE_STATE_PAID
    if has_ever_paid(workspace):
        return WORKSPACE_STATE_FREE
    # An instance with no active plans has nothing to buy; locking it would block every workspace.
    if not Plan.objects.filter(is_active=True).exists():
        return WORKSPACE_STATE_PAID
    return WORKSPACE_STATE_LOCKED


def schedule_free_plan(workspace) -> Dict[str, Any]:
    """Let the workspace's paid plan run out and fall back to the free plan.

    Nothing is charged or refunded. The paid subscription stops renewing (``auto_renew``
    is turned off) and entitlements stop reading it once ``ends_at`` has passed. The
    returned ``effective_at`` is the date the free plan takes over.
    """
    plan = resolve_workspace_plan(workspace)
    if plan is None or plan.code == FREE_PLAN_CODE:
        return {"status": "already_free", "effective_at": None}

    if not _active_subscriptions().filter(workspace=workspace).exists():
        # the paid plan comes from the owner's own subscription, which this route does not touch
        return {"status": "not_workspace_subscription", "effective_at": None}

    # a queued plan change is paid time too, so the free plan starts after it
    paid = _unexpired_subscriptions().filter(workspace=workspace)
    paid.update(auto_renew=False)
    latest = _most_recent(paid)
    return {
        "status": "scheduled",
        "effective_at": latest.ends_at if latest is not None else None,
    }


def queued_workspace_subscription(workspace):
    """The next plan already paid for that has not begun, or None."""
    return (
        Subscription.objects.filter(workspace=workspace, status=SubscriptionStatus.ACTIVE, starts_at__gt=timezone.now())
        .select_related("plan")
        .order_by("starts_at")
        .first()
    )


def get_seat_usage(workspace) -> int:
    """Seats taken right now: active human members plus pending invitations.

    An invitation already holds a seat, which is why accepting one never
    changes this number.
    """
    if workspace is None:
        return 0

    active_members = WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False).count()
    pending_invitations = WorkspaceMemberInvite.objects.filter(workspace=workspace, responded_at__isnull=True).count()
    return active_members + pending_invitations


def _instance_free_seat_limit() -> Optional[int]:
    """Seat cap for workspaces with no plan, read from instance configuration.

    An empty or malformed value means unlimited so a bad setting can never lock
    an existing installation out.
    """
    (raw_value,) = get_workspace_free_seat_limit()
    if raw_value is None:
        return None

    text = str(raw_value).strip()
    if not text:
        return None

    try:
        value = int(text)
    except (TypeError, ValueError):
        return None

    return value if value > 0 else None


def get_seat_limit(workspace) -> Optional[int]:
    """Maximum seats for the workspace, or None when unlimited.

    A paid workspace can fill what it bought, or what its plan gives away when
    that is more. The free plan sells no seats, so its own cap applies.
    """
    subscription = resolve_workspace_subscription(workspace)
    if subscription is not None and subscription.plan.code != FREE_PLAN_CODE:
        return max(subscription.seats, subscription.plan.included_seats)

    plan = resolve_workspace_plan(workspace)
    if plan is None:
        return _instance_free_seat_limit()
    return plan.max_seats


def seat_limit_rejection(
    workspace, additional: int = 1, message: str = SEAT_LIMIT_REACHED_MESSAGE
) -> Optional[Dict[str, Any]]:
    """Error body for a refused seat operation, or None when it may proceed.

    ``message`` only changes the human readable ``error`` line so a caller can
    name the operation that was refused.  The machine readable keys never move,
    every client reads the same body shape.
    """
    limit = get_seat_limit(workspace)
    if limit is None:
        return None

    seats_used = get_seat_usage(workspace)
    requested = max(int(additional or 0), 0)
    if seats_used + requested <= limit:
        return None

    return {
        "error": message,
        "code": SEAT_LIMIT_REACHED_CODE,
        "seat_limit": limit,
        "seats_used": seats_used,
    }


def invitation_join_rejection(invitation, user) -> Optional[Dict[str, Any]]:
    """Refusal for turning ``invitation`` into a membership of ``user``, or None when it may proceed."""
    if WorkspaceMember.objects.filter(workspace_id=invitation.workspace_id, member=user, is_active=True).exists():
        return None
    # a pending workspace invitation already holds its seat, any other invitation does not
    holds_a_seat = isinstance(invitation, WorkspaceMemberInvite) and invitation.responded_at is None
    return seat_limit_rejection(invitation.workspace, additional=0 if holds_a_seat else 1)


def check_seat_availability(workspace, additional: int = 1) -> Tuple[bool, Optional[str]]:
    """Whether ``additional`` more seats fit, with the Persian reason when not."""
    rejection = seat_limit_rejection(workspace, additional=additional)
    if rejection is None:
        return True, None
    return False, rejection["error"]


def resolve_grants(workspace, codes) -> Dict[str, Tuple[Optional[FeatureFlag], Optional[PlanFeatureFlag]]]:
    """Per code, the flag and the plan's grant of it, or ``(None, None)`` when the workspace does not have it.

    This is the ONE implementation of the rule: what the workspace's plan says about a flag wins; a
    plan that says nothing (and a workspace with no plan) falls back to the system default; and a
    feature the workspace admin switched off stays off. ``has_feature`` and ``feature_limit`` both
    reach it through ``_resolve_active_grant``, so they cannot disagree about the same switch.

    A returned flag with no grant means the default (or the trial) gave it, with no numeric bound.
    Several codes cost the same queries as one.
    """
    answers = dict.fromkeys(codes, (None, None))
    if workspace is None:
        return answers
    flags = {flag.code: flag for flag in FeatureFlag.objects.filter(code__in=[code for code in codes if code])}
    if not flags:
        return answers

    # Trial: every feature is on, with no plan grant and no numeric bound.
    if gate_enabled() and workspace_access_state(workspace) == WORKSPACE_STATE_TRIAL:
        answers.update({code: (flag, None) for code, flag in flags.items()})
        return answers

    plan = resolve_workspace_plan(workspace)
    grants = {}
    if plan is not None:
        rows = PlanFeatureFlag.objects.filter(plan=plan, feature_flag__in=flags.values())
        grants = {grant.feature_flag_id: grant for grant in rows}
    allowed = {}
    for code, flag in flags.items():
        grant = grants.get(flag.id)
        if grant.is_enabled if grant is not None else flag.on_by_default:
            allowed[code] = (flag, grant)
    if allowed:
        switched_off = set(
            WorkspaceFeatureFlag.objects.filter(
                workspace=workspace, feature_flag__in=[flag for flag, _ in allowed.values()], is_enabled=False
            ).values_list("feature_flag_id", flat=True)
        )
        answers.update({code: pair for code, pair in allowed.items() if pair[0].id not in switched_off})
    return answers


def _resolve_active_grant(workspace, code: str) -> Tuple[Optional[FeatureFlag], Optional[PlanFeatureFlag]]:
    """``resolve_grants`` for one code."""
    return resolve_grants(workspace, [code])[code]


def plan_has_feature(plan, code: str) -> bool:
    """Whether a plan on sale gives the flag, for questions asked before anyone holds that plan."""
    feature_flag = FeatureFlag.objects.filter(code=code).first()
    if feature_flag is None:
        return False
    grant = PlanFeatureFlag.objects.filter(plan=plan, feature_flag=feature_flag).first()
    return grant.is_enabled if grant is not None else feature_flag.on_by_default


def has_feature(workspace, code: str) -> bool:
    """True when the plan, or else the system default, gives the flag and it is not switched off here.

    Delegates to ``_resolve_active_grant`` so it cannot come to disagree with
    ``feature_limit`` about the same switch.
    """
    feature_flag, _grant = _resolve_active_grant(workspace, code)
    return feature_flag is not None


def feature_limit(workspace, code: str) -> Optional[int]:
    """The effective numeric limit of a ``number`` feature flag, or None.

    None means "this question does not apply", and it covers every case that is
    not a countable bound: the flag is not a number flag, the plan does not grant
    it, the workspace has not switched it on, the catalogue row is inactive, or
    there is no such flag at all. ``0`` is a bound -- "none allowed" -- and is
    returned as ``0``.

    The three layers are NOT restated here. ``_resolve_active_grant`` is the
    single implementation of "the flag exists, the plan grants it, the workspace
    switched it on", and ``has_feature`` calls the same helper. Two hand-written
    copies of that sequence is how they drift: a later fix to one would leave
    the other answering a different question about the same switch, and a
    feature reported off while still reporting a limit is one a caller starts
    trusting. Sharing the helper removes the possibility rather than documenting
    the risk.

    Phase 2 has no production caller for this yet. It is written and tested now
    so that Phase 3 gates its first real capability on proven behaviour rather
    than on a function nobody has run.
    """
    feature_flag, grant = _resolve_active_grant(workspace, code)
    if feature_flag is None or feature_flag.limit_type != LIMIT_TYPE_NUMBER:
        return None
    # No grant while the flag is on means the trial: every feature is on with no bound.
    if grant is None:
        return None

    # A granted number flag with no stored limit cannot be gated on, so it grants
    # nothing rather than granting an unbounded amount by accident. The
    # serializer refuses creating that row; this handles one that predates it.
    #
    # ``None`` and ``0`` are different answers and must stay different: None is
    # "no bound is known", 0 is "none allowed". A caller writing
    # ``if not limit:`` conflates them and treats a workspace allowed zero of
    # something as one with no limit at all.
    return grant.limit_value


def get_project_usage(workspace) -> int:
    """Projects the workspace currently holds against its limit.

    Archived projects are history, not capacity, so they do not count. Soft
    deleted rows are already excluded by the model's own manager.
    """
    if workspace is None:
        return 0

    return Project.objects.filter(workspace=workspace, archived_at__isnull=True).count()


def feature_limit_rejection(workspace, code: str, used: int, additional: int = 1) -> Optional[Dict[str, Any]]:
    """Error body for a refused countable capability, or None when it may proceed.

    Four answers, and the order they are asked in is deliberate:

    1. The catalogue row is missing or inactive -> ``None``, allowed. The flag
       catalogue is opt-in configuration an instance admin fills in, so an
       installation that has never created the row must keep the behaviour it
       had before the gate existed. Failing closed here would take a capability
       away from every workspace on every installation the moment the code
       shipped, which is a worse outcome than an ungated capability.
    2. The plan does not grant it, or the workspace switched it off ->
       ``feature_not_in_plan``. This is the branch the acceptance criterion
       names: off really does mean the capability does not work.
    3. A ``number`` flag with a stored bound -> allowed while
       ``used + additional`` fits, refused past that.
    4. A ``number`` flag with no stored bound -> ``feature_limit_unset``.
       Treating an unknown bound as unlimited is how a workspace gets an
       unbounded amount of a countable thing by accident; the plan serializer
       already refuses to create such a row, and this catches the older ones.

    A non-number flag that is granted and switched on is treated as "on, no
    bound" -- for a countable capability the operator has to register the flag
    as ``number`` or ``unlimited``, and ``boolean`` then behaves as unlimited
    rather than silently refusing.
    """
    if workspace is None:
        return None

    feature_flag = FeatureFlag.objects.filter(code=code).first()
    if feature_flag is None:
        return None

    if not has_feature(workspace, code):
        return {
            "error": FEATURE_NOT_IN_PLAN_MESSAGE,
            "code": FEATURE_NOT_IN_PLAN_CODE,
        }

    if feature_flag.limit_type != LIMIT_TYPE_NUMBER:
        return None

    # Trial: the feature is on with no bound. feature_limit returns None here, which
    # means "no bound" during trial, so it must not be read as an unset limit.
    if gate_enabled() and workspace_access_state(workspace) == WORKSPACE_STATE_TRIAL:
        return None

    limit = feature_limit(workspace, code)
    requested = max(int(additional or 0), 0)
    counted = max(int(used or 0), 0)

    # on by default and no number in the plan: nothing to hold the workspace to
    if limit is None and feature_flag.on_by_default:
        return None

    if limit is None:
        return {
            "error": FEATURE_LIMIT_UNSET_MESSAGE,
            "code": FEATURE_LIMIT_UNSET_CODE,
            "used": counted,
        }

    if counted + requested <= limit:
        return None

    unit = (feature_flag.unit_label or "").strip()
    template = FEATURE_LIMIT_REACHED_TEMPLATE if unit else FEATURE_LIMIT_REACHED_NO_UNIT_TEMPLATE
    return {
        "error": template.format(unit=unit, used=counted, limit=limit),
        "code": FEATURE_LIMIT_REACHED_CODE,
        "limit": limit,
        "used": counted,
    }


def project_limit_rejection(workspace, additional: int = 1) -> Optional[Dict[str, Any]]:
    """Error body for a refused project creation, or None when it may proceed.

    Named for the resource rather than the flag, matching
    ``seat_limit_rejection``: a caller refuses an operation, and which flag
    represents it stays in here.
    """
    return feature_limit_rejection(
        workspace,
        PROJECT_LIMIT_FLAG_CODE,
        used=get_project_usage(workspace),
        additional=additional,
    )


def feature_gate_rejection(workspace, code: str, message: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """403 body when the workspace does not have this feature, or None when it does.

    A missing catalogue row returns None (allowed), so an installation that never registered the
    flag keeps behaving as it did before the gate existed. Otherwise ``has_feature`` decides:
    the plan first, then the system default, then the workspace's own switch.
    """
    if workspace is None:
        return None

    feature_flag = FeatureFlag.objects.filter(code=code).first()
    if feature_flag is None:
        return None

    if not has_feature(workspace, code):
        return {
            "error": message or FEATURE_NOT_IN_PLAN_MESSAGE,
            "code": FEATURE_NOT_IN_PLAN_CODE,
        }

    return None


def external_notification_channels_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, EXTERNAL_NOTIFICATION_CHANNELS_FLAG_CODE)


def project_manager_role_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, PROJECT_MANAGER_ROLE_FLAG_CODE)


def task_blocking_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace,
        TASK_BLOCKING_FLAG_CODE,
        message=TASK_BLOCKING_NOT_IN_PLAN_MESSAGE,
    )


def work_item_sections_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace,
        WORK_ITEM_SECTIONS_FLAG_CODE,
        message=WORK_ITEM_SECTIONS_NOT_IN_PLAN_MESSAGE,
    )


def estimate_type_rejection(workspace, estimate_type: str) -> Optional[Dict[str, Any]]:
    code = {"time": ESTIMATE_TIME_FLAG_CODE, "cost": ESTIMATE_COST_FLAG_CODE}.get(estimate_type)
    if code is None:
        return None
    return feature_gate_rejection(workspace, code, message=ESTIMATE_TYPE_NOT_IN_PLAN_MESSAGE)


def multiple_estimates_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace,
        MULTIPLE_ESTIMATES_FLAG_CODE,
        message=MULTIPLE_ESTIMATES_NOT_IN_PLAN_MESSAGE,
    )


def estimate_spend_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, ESTIMATE_SPEND_FLAG_CODE, message=ESTIMATE_SPEND_NOT_IN_PLAN_MESSAGE)


def module_hierarchy_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, MODULE_HIERARCHY_FLAG_CODE, message=MODULE_HIERARCHY_NOT_IN_PLAN_MESSAGE)


def project_mindmap_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, PROJECT_MINDMAP_FLAG_CODE, message=PROJECT_MINDMAP_NOT_IN_PLAN_MESSAGE)


def time_allocation_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, TIME_ALLOCATION_FLAG_CODE, message=TIME_ALLOCATION_NOT_IN_PLAN_MESSAGE)


def project_report_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, PROJECT_REPORT_FLAG_CODE, message=PROJECT_REPORT_NOT_IN_PLAN_MESSAGE)


def project_report_work_items_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace, PROJECT_REPORT_WORK_ITEMS_FLAG_CODE, message=PROJECT_REPORT_WORK_ITEMS_NOT_IN_PLAN_MESSAGE
    )


def work_item_progress_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace, WORK_ITEM_PROGRESS_FLAG_CODE, message=WORK_ITEM_PROGRESS_NOT_IN_PLAN_MESSAGE
    )


def project_dashboard_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, PROJECT_DASHBOARD_FLAG_CODE, message=PROJECT_DASHBOARD_NOT_IN_PLAN_MESSAGE)


def estimate_accuracy_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, ESTIMATE_ACCURACY_FLAG_CODE, message=ESTIMATE_ACCURACY_NOT_IN_PLAN_MESSAGE)


def company_dashboard_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, COMPANY_DASHBOARD_FLAG_CODE, message=COMPANY_DASHBOARD_NOT_IN_PLAN_MESSAGE)


def company_dashboard_cost_rejection(workspace) -> Optional[Dict[str, Any]]:
    """The cost tab of the company dashboard."""
    return feature_gate_rejection(workspace, COMPANY_DASHBOARD_COST_FLAG_CODE)


def company_dashboard_capacity_rejection(workspace) -> Optional[Dict[str, Any]]:
    """The capacity figures (allocation against logged time) of the company dashboard's People tab."""
    return feature_gate_rejection(workspace, COMPANY_DASHBOARD_CAPACITY_FLAG_CODE)


def team_dashboard_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, TEAM_DASHBOARD_FLAG_CODE, message=TEAM_DASHBOARD_NOT_IN_PLAN_MESSAGE)


def project_currency_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, PROJECT_CURRENCY_FLAG_CODE, message=PROJECT_CURRENCY_NOT_IN_PLAN_MESSAGE)


def teams_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, TEAMS_FLAG_CODE, message=TEAMS_NOT_IN_PLAN_MESSAGE)


def estimate_rollup_enabled(workspace) -> bool:
    """Whether parents take points, time and cost from their sub-work items."""
    return feature_gate_rejection(workspace, ESTIMATE_ROLLUP_FLAG_CODE) is None


def state_rollup_enabled(workspace) -> bool:
    """Whether a parent work item or module follows the state of its children.

    Both the plan flag and the workspace's workflow setting must allow it.
    """
    # imported here: the workflow catalog reads the db models, which import this module's neighbours
    from plane.utils.workflow_settings import effective_setting

    if feature_gate_rejection(workspace, STATE_ROLLUP_FLAG_CODE) is not None:
        return False
    return bool(effective_setting(workspace, "state_rollup")["enabled"])


def member_hourly_rate_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace, MEMBER_HOURLY_RATE_FLAG_CODE, message=MEMBER_HOURLY_RATE_NOT_IN_PLAN_MESSAGE
    )


def multi_currency_rate_rejection(workspace) -> Optional[Dict[str, Any]]:
    """Refused means a member holds one hourly rate at a time, whatever its currency."""
    return feature_gate_rejection(workspace, MULTI_CURRENCY_RATE_FLAG_CODE)


def member_rate_required_rejection(workspace) -> Optional[Dict[str, Any]]:
    """Refused means people join a project whether or not they have an hourly rate."""
    return feature_gate_rejection(workspace, MEMBER_RATE_REQUIRED_FLAG_CODE)


def work_item_log_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, WORK_ITEM_LOG_FLAG_CODE, message=WORK_ITEM_LOG_NOT_IN_PLAN_MESSAGE)


def editor_references_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(workspace, EDITOR_REFERENCES_FLAG_CODE, message=EDITOR_REFERENCES_NOT_IN_PLAN_MESSAGE)


def running_timer_indicator_rejection(workspace) -> Optional[Dict[str, Any]]:
    """Why work item views cannot show who is tracking time, or None when they can."""
    return time_tracking_rejection(workspace) or feature_gate_rejection(
        workspace,
        RUNNING_TIMER_INDICATOR_FLAG_CODE,
        message=RUNNING_TIMER_INDICATOR_NOT_IN_PLAN_MESSAGE,
    )


def pages_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace,
        PAGES_FLAG_CODE,
        message=PAGES_NOT_IN_PLAN_MESSAGE,
    )


def ai_features_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace,
        AI_FEATURES_FLAG_CODE,
        message=AI_FEATURES_NOT_IN_PLAN_MESSAGE,
    )


def time_tracking_rejection(workspace) -> Optional[Dict[str, Any]]:
    return feature_gate_rejection(
        workspace,
        TIME_TRACKING_FLAG_CODE,
        message=TIME_TRACKING_NOT_IN_PLAN_MESSAGE,
    )


def grantable_feature_codes(workspace) -> List[str]:
    """Feature codes this workspace may use: the plan's answer, else the system default."""
    plan = resolve_workspace_plan(workspace)
    said = (
        dict(PlanFeatureFlag.objects.filter(plan=plan).values_list("feature_flag_id", "is_enabled"))
        if plan is not None
        else {}
    )
    return [
        flag.code for flag in FeatureFlag.objects.order_by("category", "code") if said.get(flag.id, flag.on_by_default)
    ]


def get_feature_flag_rows(workspace) -> List[Dict[str, Any]]:
    """Every feature flag with this workspace's access state."""
    # During trial every feature is on, so the rows must say so too, or the UI hides what the API allows.
    in_trial = gate_enabled() and workspace_access_state(workspace) == WORKSPACE_STATE_TRIAL
    grantable = set(grantable_feature_codes(workspace))
    switched_off = set(
        WorkspaceFeatureFlag.objects.filter(workspace=workspace, is_enabled=False).values_list(
            "feature_flag__code", flat=True
        )
    )

    return [
        {
            "code": feature_flag.code,
            "name": feature_flag.name,
            "description": feature_flag.description,
            "category": feature_flag.category,
            "is_public": feature_flag.is_public,
            "has_access": in_trial or feature_flag.code in grantable,
            "is_enabled": in_trial or (feature_flag.code in grantable and feature_flag.code not in switched_off),
        }
        for feature_flag in FeatureFlag.objects.order_by("category", "code")
    ]


def get_workspace_entitlement(workspace) -> Dict[str, Any]:
    """Everything a workspace needs to render its plan, seats and feature UI."""
    plan = resolve_workspace_plan(workspace)
    seat_limit = get_seat_limit(workspace)
    seats_used = get_seat_usage(workspace)
    queued = queued_workspace_subscription(workspace)
    current = current_workspace_subscription(workspace)

    return {
        "scheduled_plan": (
            {
                "code": queued.plan.code,
                "name": queued.plan.name,
                "seats": queued.seats,
                "starts_at": queued.starts_at.isoformat(),
            }
            if queued is not None
            else None
        ),
        "plan": (
            {
                "code": plan.code,
                "name": plan.name,
                "description": plan.description,
                "access_level": plan.access_level,
                "is_free": plan.code == FREE_PLAN_CODE,
            }
            if plan is not None
            else None
        ),
        "seat_limit": seat_limit,
        "seats_used": seats_used,
        "seats_remaining": None if seat_limit is None else max(0, seat_limit - seats_used),
        "subscription_ends_at": current.ends_at.isoformat() if current is not None and current.ends_at else None,
        # the term the running period was bought for, so checkout can start from it
        "subscription_months": current.months if current is not None else None,
        "feature_flags": get_feature_flag_rows(workspace),
    }
