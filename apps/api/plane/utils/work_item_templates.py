# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Applying a work item template to a product: dates in working days, checks and task creation."""

# Python imports
from datetime import date, timedelta

# Django imports
from django.db import transaction
from django.db.models import Q

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import (
    Issue,
    IssueRelation,
    Project,
    ProjectMember,
    TemplateApplication,
    TemplateApplicationItem,
    WorkspaceMember,
)
from plane.db.models.issue import IssueRelationChoices
from plane.utils.uuid import is_valid_uuid

ADMIN, MEMBER = 20, 15
SATURDAY = 5
# Dates outside these years are typing mistakes and could overflow the date arithmetic.
MIN_YEAR, MAX_YEAR = 1900, 2200


def to_workday(day: date) -> date:
    """A weekend day moves to the next Monday."""
    while day.weekday() >= SATURDAY:
        day += timedelta(days=1)
    return day


def add_workdays(day: date, count: int) -> date:
    """The working day `count` working days after `day`; weekends are skipped, holidays are not known."""
    day = to_workday(day)
    weeks, rest = divmod(count, 5)
    day += timedelta(weeks=weeks)
    while rest:
        day += timedelta(days=1)
        if day.weekday() < SATURDAY:
            rest -= 1
    return day


def step_dates(start: date, offset: int, duration: int):
    """Start and target date of a step; the last day of the duration is included."""
    begin = add_workdays(start, offset)
    return begin, add_workdays(begin, duration - 1)


def can_create_in_project(user, project):
    """The rule of `allow_permission([ADMIN, MEMBER])` for a project that is not in the URL."""
    membership = ProjectMember.objects.filter(project=project, member=user, is_active=True).values_list(
        "role", flat=True
    )
    role = membership.first()
    if role is None:
        return False
    if role >= MEMBER:
        return True
    return WorkspaceMember.objects.filter(
        workspace_id=project.workspace_id, member=user, role=ADMIN, is_active=True
    ).exists()


def _project_writers(project_id, user_ids):
    return set(
        ProjectMember.objects.filter(
            project_id=project_id, member_id__in=user_ids, role__gte=MEMBER, is_active=True, member__is_active=True
        ).values_list("member_id", flat=True)
    )


def parse_date(value, field):
    if value in (None, ""):
        return None
    try:
        day = date.fromisoformat(str(value))
    except ValueError:
        raise serializers.ValidationError({field: "Date must be in YYYY-MM-DD format."})
    if not MIN_YEAR <= day.year <= MAX_YEAR:
        raise serializers.ValidationError({field: f"The year must be from {MIN_YEAR} to {MAX_YEAR}."})
    return day


def build_plan(template, product, project, start, overrides):
    """
    The tasks a template would create, with warnings. `overrides` maps a step index to
    the fields changed in the preview: `assignee_id` (None clears it), `start_date`, `target_date`.
    """
    steps = list(template.steps.all())
    for index in overrides:
        if not 0 <= index < len(steps):
            raise serializers.ValidationError({"steps": f"Unknown step index {index}."})

    day0 = to_workday(start)
    wanted = {}
    items = []
    for index, step in enumerate(steps):
        change = overrides.get(index, {})
        begin, end = step_dates(day0, step.start_offset_days, step.duration_days)
        begin = parse_date(change.get("start_date"), "start_date") or begin
        end = parse_date(change.get("target_date"), "target_date") or end
        if begin > end:
            raise serializers.ValidationError({"steps": f"Step {index}: start date is after target date."})
        assignee_id = change["assignee_id"] if "assignee_id" in change else step.assignee_id
        if assignee_id and not is_valid_uuid(str(assignee_id)):
            raise serializers.ValidationError({"steps": f"Step {index}: the assignee is not valid."})
        if assignee_id:
            wanted[index] = str(assignee_id)
        items.append(
            {
                "index": index,
                "name": step.name,
                "description_html": step.description_html,
                "priority": step.priority,
                "assignee_id": str(assignee_id) if assignee_id else None,
                "start_date": begin,
                "target_date": end,
                "warnings": [],
            }
        )

    writers = {str(user_id) for user_id in _project_writers(project.id, set(wanted.values()))}
    for index, assignee_id in wanted.items():
        if assignee_id not in writers:
            if index in overrides and "assignee_id" in overrides[index]:
                raise serializers.ValidationError(
                    {"steps": f"Step {index}: the assignee is not a member of the project."}
                )
            items[index]["assignee_id"] = None
            items[index]["warnings"].append({"code": "ASSIGNEE_NOT_PROJECT_MEMBER", "assignee_id": assignee_id})

    if product.target_date:
        for item in items:
            if item["target_date"] > product.target_date:
                item["warnings"].append({"code": "AFTER_PRODUCT_END", "product_target_date": product.target_date})

    warnings = []
    if product.state_id and product.state.group in ("completed", "cancelled"):
        warnings.append({"code": "PRODUCT_CLOSED"})
    earlier = (
        TemplateApplication.objects.filter(product=product)
        .filter(Q(template=template) | Q(template__isnull=True, template_name=template.name))
        .order_by("-created_at")
        .first()
    )
    if earlier is not None:
        warnings.append(
            {"code": "ALREADY_APPLIED", "applied_at": earlier.created_at, "applied_by": earlier.created_by_id}
        )
    return {"start_date": day0, "items": items, "warnings": warnings}


def create_from_plan(template, product, project, plan, user):
    """Creates the tasks of a plan in one transaction. Returns the application and the new tasks."""
    # Imported here: the serializers import this package's neighbours.
    from plane.app.serializers import IssueCreateSerializer

    same_project = project.id == product.project_id
    with transaction.atomic():
        application = TemplateApplication.objects.create(
            workspace_id=project.workspace_id,
            template=template,
            template_name=template.name,
            product=product,
            project=project,
            start_date=plan["start_date"],
        )
        tasks = []
        for item in plan["items"]:
            data = {
                "name": item["name"],
                "description_html": item["description_html"],
                "priority": item["priority"],
                "start_date": item["start_date"].isoformat(),
                "target_date": item["target_date"].isoformat(),
                "assignee_ids": [item["assignee_id"]] if item["assignee_id"] else [],
            }
            if same_project:
                data["parent_id"] = str(product.id)
            serializer = IssueCreateSerializer(
                data=data,
                context={
                    "project_id": project.id,
                    "workspace_id": project.workspace_id,
                    # An empty assignee in the template stays empty.
                    "default_assignee_id": None,
                    "tasks_only": True,
                },
            )
            serializer.is_valid(raise_exception=True)
            task = serializer.save()
            tasks.append((task, data))
            TemplateApplicationItem.objects.create(application=application, issue=task, step_index=item["index"])

        relations = []
        if not same_project:
            relations += [
                IssueRelation(
                    issue=product,
                    related_issue=task,
                    relation_type=IssueRelationChoices.RELATES_TO,
                    project_id=product.project_id,
                    workspace_id=product.workspace_id,
                    created_by=user,
                    updated_by=user,
                )
                for task, _ in tasks
            ]
        if template.link_sequence:
            relations += [
                IssueRelation(
                    issue=later,
                    related_issue=earlier,
                    relation_type=IssueRelationChoices.BLOCKED_BY,
                    project_id=project.id,
                    workspace_id=project.workspace_id,
                    created_by=user,
                    updated_by=user,
                )
                for (earlier, _), (later, _) in zip(tasks, tasks[1:])
            ]
        IssueRelation.objects.bulk_create(relations)
    return application, tasks


def target_project(workspace_id, project_id):
    if not project_id:
        return None
    return Project.objects.filter(
        pk=project_id, workspace_id=workspace_id, archived_at__isnull=True, deleted_at__isnull=True
    ).first()


def product_of(slug, project_id, issue_id):
    return (
        Issue.issue_objects.filter(pk=issue_id, project_id=project_id, workspace__slug=slug, type__kind="product")
        .select_related("state", "project")
        .first()
    )
