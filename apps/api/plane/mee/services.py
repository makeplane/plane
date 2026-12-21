from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from plane.mee.models import Direction, Evaluation, IndicatorTarget, Unit
from plane.rbac.models import RoleAssignment, TeamMembership


def resolve_target_assignee_ids(target):
    assignee_ids = set(target.assignees.values_list("id", flat=True))
    if target.assignee_role_id:
        assignee_ids.update(
            RoleAssignment.objects.filter(
                workspace_id=target.workspace_id,
                role_id=target.assignee_role_id,
                is_active=True,
                deleted_at__isnull=True,
            ).values_list("user_id", flat=True)
        )
    if target.assignee_team_id:
        assignee_ids.update(
            TeamMembership.objects.filter(
                workspace_id=target.workspace_id,
                team_id=target.assignee_team_id,
                is_active=True,
                deleted_at__isnull=True,
            ).values_list("member_id", flat=True)
        )
    return sorted(str(user_id) for user_id in assignee_ids if user_id)


@transaction.atomic
def sync_target_evaluations(target):
    """Create evaluation rows for all current assignees; remove stale pending ones."""
    assignee_ids = resolve_target_assignee_ids(target)
    created = 0
    for user_id in assignee_ids:
        if not Evaluation.all_objects.filter(
            target=target, responsible_id=user_id, deleted_at__isnull=True
        ).exists():
            Evaluation.objects.create(
                workspace_id=target.workspace_id,
                target=target,
                indicator_id=target.indicator_id,
                period_id=target.period_id,
                responsible_id=user_id,
                created_by_id=target.created_by_id,
            )
            created += 1

    if assignee_ids:
        stale = Evaluation.objects.filter(target=target, status="pending").exclude(responsible_id__in=assignee_ids)
        stale.update(deleted_at=timezone.now())
    return created


def calculate_achievement(indicator, target, actual_value=None, actual_text=""):
    """Return (achievement_percent, weighted_score)."""
    achievement = None
    if indicator.unit == Unit.TEXT or indicator.direction == Direction.EXACT and indicator.unit == Unit.TEXT:
        actual = (actual_text or "").strip().lower()
        expected = (target.target_text or "").strip().lower()
        achievement = Decimal("100") if actual and actual == expected else Decimal("0")
    else:
        if actual_value is None or target.target_value is None:
            return None, None
        actual = Decimal(actual_value)
        expected = Decimal(target.target_value)
        if indicator.direction == Direction.HIGHER_BETTER:
            if expected == 0:
                achievement = Decimal("100") if actual >= 0 else Decimal("0")
            else:
                achievement = (actual / expected) * Decimal("100")
        elif indicator.direction == Direction.LOWER_BETTER:
            if actual == 0:
                achievement = Decimal("100") if expected >= 0 else Decimal("0")
            elif expected < 0:
                achievement = (actual / expected) * Decimal("100")
            else:
                achievement = (expected / actual) * Decimal("100")
        else:  # EXACT
            achievement = Decimal("100") if actual == expected else Decimal("0")

    achievement = achievement.quantize(Decimal("0.01"))
    weight = Decimal(target.weight or 1)
    weighted = (achievement * weight).quantize(Decimal("0.01"))
    return achievement, weighted


def submit_evaluation(evaluation, actual_value=None, actual_text="", notes="", evidence_url="", user=None):
    if evaluation.deleted_at is not None:
        raise ValueError("Evaluation has been removed.")
    if evaluation.period.status == "closed":
        raise ValueError("This evaluation period is closed.")
    if evaluation.status == "approved":
        raise ValueError("Approved evaluations cannot be modified.")
    if evaluation.indicator.unit == Unit.TEXT:
        if not (actual_text or "").strip():
            raise ValueError("actual_text is required for text indicators.")
    else:
        if actual_value is None or str(actual_value).strip() == "":
            raise ValueError("actual_value is required for numeric indicators.")

    evaluation.actual_value = Decimal(str(actual_value)) if actual_value not in (None, "") else None
    evaluation.actual_text = actual_text or ""
    evaluation.notes = notes or ""
    evaluation.evidence_url = evidence_url or ""
    achievement, weighted = calculate_achievement(
        evaluation.indicator, evaluation.target, evaluation.actual_value, evaluation.actual_text
    )
    evaluation.achievement_percent = achievement
    evaluation.weighted_score = weighted
    evaluation.status = "submitted"
    evaluation.submitted_by = user
    evaluation.submitted_at = timezone.now()
    evaluation.save()
    return evaluation


def review_evaluation(evaluation, decision, reviewer, review_notes=""):
    if evaluation.status != "submitted":
        raise ValueError("Only submitted evaluations can be reviewed.")
    normalized = (decision or "").strip().lower()
    if normalized in ("approve", "approved"):
        evaluation.status = "approved"
    elif normalized in ("reject", "rejected"):
        evaluation.status = "rejected"
    else:
        raise ValueError("decision must be approve or reject.")
    evaluation.reviewed_by = reviewer
    evaluation.reviewed_at = timezone.now()
    evaluation.review_notes = review_notes or ""
    evaluation.save()
    return evaluation


def build_evaluation_queryset(workspace, filters):
    qs = Evaluation.objects.filter(workspace=workspace).select_related(
        "indicator", "period", "responsible", "target", "submitted_by", "reviewed_by"
    )
    period_id = filters.get("period_id")
    if period_id:
        qs = qs.filter(period_id=period_id)
    indicator_id = filters.get("indicator_id")
    if indicator_id:
        qs = qs.filter(indicator_id=indicator_id)
    framework_id = filters.get("framework_id")
    if framework_id:
        qs = qs.filter(indicator__framework_id=framework_id)
    status_value = filters.get("status")
    if status_value:
        qs = qs.filter(status=status_value)
    responsible_id = filters.get("responsible_id")
    if responsible_id:
        qs = qs.filter(responsible_id=responsible_id)
    target_id = filters.get("target_id")
    if target_id:
        qs = qs.filter(target_id=target_id)
    return qs


def summarize_evaluations(workspace, filters):
    qs = build_evaluation_queryset(workspace, filters)
    totals = qs.aggregate(
        total=Count("id"),
        pending=Count("id", filter=Q(status="pending")),
        submitted=Count("id", filter=Q(status="submitted")),
        approved=Count("id", filter=Q(status="approved")),
        rejected=Count("id", filter=Q(status="rejected")),
        avg_achievement=Avg("achievement_percent"),
        avg_weighted_score=Avg("weighted_score"),
        total_weight=Sum("target__weight"),
    )
    evaluated_count = totals["submitted"] + totals["approved"] + totals["rejected"]
    totals["evaluated"] = evaluated_count
    totals["completion_rate"] = (
        round((evaluated_count / totals["total"]) * 100, 2) if totals["total"] else 0.0
    )

    per_indicator = []
    indicator_rows = (
        qs.values(
            "indicator_id",
            "indicator__code",
            "indicator__name",
            "indicator__unit",
            "indicator__direction",
        )
        .annotate(
            total=Count("id"),
            submitted=Count("id", filter=Q(status="submitted")),
            approved=Count("id", filter=Q(status="approved")),
            rejected=Count("id", filter=Q(status="rejected")),
            pending=Count("id", filter=Q(status="pending")),
            avg_achievement=Avg("achievement_percent"),
            avg_weighted_score=Avg("weighted_score"),
        )
        .order_by("indicator__code")
    )
    for row in indicator_rows:
        evaluated = row["submitted"] + row["approved"] + row["rejected"]
        per_indicator.append(
            {
                "indicator_id": str(row["indicator_id"]),
                "code": row["indicator__code"],
                "name": row["indicator__name"],
                "unit": row["indicator__unit"],
                "direction": row["indicator__direction"],
                "total": row["total"],
                "pending": row["pending"],
                "submitted": row["submitted"],
                "approved": row["approved"],
                "rejected": row["rejected"],
                "evaluated": evaluated,
                "completion_rate": round((evaluated / row["total"]) * 100, 2) if row["total"] else 0.0,
                "avg_achievement": float(row["avg_achievement"]) if row["avg_achievement"] is not None else None,
                "avg_weighted_score": (
                    float(row["avg_weighted_score"]) if row["avg_weighted_score"] is not None else None
                ),
            }
        )

    per_assignee = []
    assignee_rows = (
        qs.values("responsible_id", "responsible__email", "responsible__first_name", "responsible__last_name")
        .annotate(
            total=Count("id"),
            submitted=Count("id", filter=Q(status="submitted")),
            approved=Count("id", filter=Q(status="approved")),
            rejected=Count("id", filter=Q(status="rejected")),
            pending=Count("id", filter=Q(status="pending")),
            avg_achievement=Avg("achievement_percent"),
            avg_weighted_score=Avg("weighted_score"),
        )
        .order_by("responsible__email")
    )
    for row in assignee_rows:
        evaluated = row["submitted"] + row["approved"] + row["rejected"]
        per_assignee.append(
            {
                "responsible_id": str(row["responsible_id"]),
                "email": row["responsible__email"],
                "display_name": f"{row['responsible__first_name']} {row['responsible__last_name']}".strip(),
                "total": row["total"],
                "pending": row["pending"],
                "submitted": row["submitted"],
                "approved": row["approved"],
                "rejected": row["rejected"],
                "evaluated": evaluated,
                "completion_rate": round((evaluated / row["total"]) * 100, 2) if row["total"] else 0.0,
                "avg_achievement": float(row["avg_achievement"]) if row["avg_achievement"] is not None else None,
                "avg_weighted_score": (
                    float(row["avg_weighted_score"]) if row["avg_weighted_score"] is not None else None
                ),
            }
        )

    totals["avg_achievement"] = (
        round(float(totals["avg_achievement"]), 2) if totals["avg_achievement"] is not None else None
    )
    totals["avg_weighted_score"] = (
        round(float(totals["avg_weighted_score"]), 2) if totals["avg_weighted_score"] is not None else None
    )
    totals["total_weight"] = float(totals["total_weight"]) if totals["total_weight"] is not None else None
    return {
        "filters": {k: str(v) for k, v in filters.items() if v},
        "totals": totals,
        "per_indicator": per_indicator,
        "per_assignee": per_assignee,
    }
