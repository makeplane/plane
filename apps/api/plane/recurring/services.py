from datetime import timedelta

from dateutil.relativedelta import relativedelta
from django.db import transaction
from django.utils import timezone

from plane.rbac.models import RoleAssignment, TeamMembership
from plane.recurring.models import Cadence, TodoItem, TodoPeriod, TodoTemplate

MAX_OCCURRENCES_PER_RUN = 5000


def local_today(now=None):
    """Return today's date in the configured local timezone (East Africa Time)."""
    return timezone.localdate(now)


def advance_start(start, cadence, interval):
    interval = max(int(interval or 1), 1)
    if cadence == Cadence.DAILY:
        return start + timedelta(days=interval)
    if cadence == Cadence.WEEKLY:
        return start + timedelta(weeks=interval)
    if cadence == Cadence.MONTHLY:
        return start + relativedelta(months=interval)
    if cadence == Cadence.QUARTERLY:
        return start + relativedelta(months=3 * interval)
    if cadence == Cadence.YEARLY:
        return start + relativedelta(years=interval)
    raise ValueError(f"Unsupported cadence: {cadence}")


def period_bounds(start, cadence, interval):
    next_start = advance_start(start, cadence, interval)
    return start, next_start - timedelta(days=1)


def resolve_assignee_ids(template):
    """Union of explicit assignees, role holders and team members."""
    assignee_ids = set(template.assignees.values_list("id", flat=True))
    if template.assignee_role_id:
        assignee_ids.update(
            RoleAssignment.objects.filter(
                workspace_id=template.workspace_id,
                role_id=template.assignee_role_id,
                is_active=True,
                deleted_at__isnull=True,
            ).values_list("user_id", flat=True)
        )
    if template.assignee_team_id:
        assignee_ids.update(
            TeamMembership.objects.filter(
                workspace_id=template.workspace_id,
                team_id=template.assignee_team_id,
                is_active=True,
                deleted_at__isnull=True,
            ).values_list("member_id", flat=True)
        )
    return sorted(str(user_id) for user_id in assignee_ids if user_id)


def calculate_progress(period):
    items = list(period.items.all())
    total = len(items)
    completed = sum(1 for item in items if item.is_completed)
    required = [item for item in items if item.is_required]
    required_completed = sum(1 for item in required if item.is_completed)
    percent = round((completed / total) * 100, 2) if total else 0.0
    return {
        "total": total,
        "completed": completed,
        "required_total": len(required),
        "required_completed": required_completed,
        "percent": percent,
    }


def recalculate_period_status(period):
    progress = calculate_progress(period)
    if progress["total"] > 0 and progress["completed"] == progress["total"]:
        period.status = "completed"
        if period.completed_at is None:
            period.completed_at = timezone.now()
    else:
        period.status = "open"
        period.completed_at = None
    period.save(update_fields=["status", "completed_at", "updated_at"])
    return period


@transaction.atomic
def generate_todos_for_template(template, now=None):
    """Generate every due occurrence up to ``now`` for one template, idempotently."""
    today = local_today(now)
    if not template.is_active or template.deleted_at is not None:
        return 0, 0
    if template.start_date > today:
        return 0, 0

    assignee_ids = resolve_assignee_ids(template)
    if not assignee_ids:
        return 0, 0

    template_items = list(template.items.all().order_by("sort_order", "created_at"))
    cursor = template.start_date
    created_periods = 0
    created_items = 0
    latest_end = template.last_generated_end

    iterations = 0
    while cursor <= today and iterations < MAX_OCCURRENCES_PER_RUN:
        iterations += 1
        period_start, period_end = period_bounds(cursor, template.cadence, template.interval)
        if template.end_date and period_start > template.end_date:
            break

        for assignee_id in assignee_ids:
            exists = TodoPeriod.all_objects.filter(
                template=template,
                assignee_id=assignee_id,
                period_start=period_start,
                deleted_at__isnull=True,
            ).exists()
            if exists:
                continue
            period = TodoPeriod.objects.create(
                workspace_id=template.workspace_id,
                template=template,
                assignee_id=assignee_id,
                project_id=template.project_id,
                name=f"{template.name} ({period_start.isoformat()} - {period_end.isoformat()})",
                cadence=template.cadence,
                period_start=period_start,
                period_end=period_end,
                due_date=period_end + timedelta(days=template.due_date_offset_days),
                created_by_id=template.created_by_id,
            )
            created_periods += 1
            items = [
                TodoItem(
                    period=period,
                    title=item.title,
                    description=item.description,
                    sort_order=item.sort_order,
                    is_required=item.is_required,
                    created_by_id=template.created_by_id,
                )
                for item in template_items
            ]
            if items:
                TodoItem.objects.bulk_create(items)
                created_items += len(items)

        if latest_end is None or period_end > latest_end:
            latest_end = period_end
        cursor = advance_start(period_start, template.cadence, template.interval)

    if latest_end and latest_end != template.last_generated_end:
        template.last_generated_end = latest_end
        template.save(update_fields=["last_generated_end", "updated_at"])

    return created_periods, created_items


def generate_due_todos(now=None, workspace=None):
    queryset = TodoTemplate.objects.filter(is_active=True, deleted_at__isnull=True, start_date__lte=local_today(now))
    if workspace is not None:
        queryset = queryset.filter(workspace=workspace)
    total_periods = 0
    total_items = 0
    for template in queryset.select_related("workspace"):
        periods, items = generate_todos_for_template(template, now=now)
        total_periods += periods
        total_items += items
    return {"generated_periods": total_periods, "generated_items": total_items}
