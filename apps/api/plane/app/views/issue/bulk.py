# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from datetime import date

from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, models, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import IssueSerializer
from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import (
    Cycle,
    CycleIssue,
    EstimatePoint,
    Issue,
    IssueAssignee,
    IssueLabel,
    IssueSequence,
    IssueSubscriber,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    StateGroup,
    Workspace,
)
from plane.utils.host import base_host
from plane.utils.uuid import convert_uuid_to_integer

from .. import BaseAPIView

MAX_BULK_ISSUES = 200
VALID_PRIORITIES = {choice[0] for choice in Issue.PRIORITY_CHOICES}
VALID_ARRAY_MODES = {"add", "replace", "remove"}


def _parse_optional_iso_date(raw):
    if raw is None or raw == "":
        return None, True
    if not isinstance(raw, str):
        return None, False
    try:
        return date.fromisoformat(raw.strip()[:10]), True
    except ValueError:
        return None, False


def _validate_issue_ids(raw_ids):
    if not isinstance(raw_ids, list) or len(raw_ids) == 0:
        return None, Response(
            {"error": "issue_ids is required and must be a non-empty list"}, status=status.HTTP_400_BAD_REQUEST
        )
    unique_ids = list(dict.fromkeys(str(i) for i in raw_ids if i))
    if len(unique_ids) > MAX_BULK_ISSUES:
        return None, Response(
            {"error": f"Maximum {MAX_BULK_ISSUES} work items can be processed at once"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return unique_ids, None


class BulkOperationIssuesEndpoint(BaseAPIView):
    """Jira-style bulk edit for work item properties with add/replace/remove modes."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        issue_ids, err = _validate_issue_ids(request.data.get("issue_ids"))
        if err is not None:
            return err

        properties = request.data.get("properties")
        if not isinstance(properties, dict) or len(properties) == 0:
            return Response({"error": "properties object is required"}, status=status.HTTP_400_BAD_REQUEST)

        modes = request.data.get("modes") or {}
        if not isinstance(modes, dict):
            return Response({"error": "modes must be an object"}, status=status.HTTP_400_BAD_REQUEST)

        issues = list(
            Issue.issue_objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                pk__in=issue_ids,
            ).select_related("state", "project", "workspace")
        )
        if not issues:
            return Response({"error": "No matching work items found"}, status=status.HTTP_404_NOT_FOUND)

        workspace = issues[0].workspace
        project = issues[0].project

        # Validate scalar fields up front before mutating
        target_state = None
        if "state_id" in properties:
            state_id = properties["state_id"]
            if not state_id:
                return Response({"error": "state_id cannot be empty"}, status=status.HTTP_400_BAD_REQUEST)
            target_state = State.objects.filter(
                pk=state_id,
                project_id=project_id,
                workspace=workspace,
                is_triage=False,
            ).first()
            if not target_state:
                return Response({"error": "Invalid state_id for this project"}, status=status.HTTP_400_BAD_REQUEST)

        if "priority" in properties:
            if properties["priority"] not in VALID_PRIORITIES:
                return Response({"error": "Invalid priority value"}, status=status.HTTP_400_BAD_REQUEST)

        parsed_start_date = None
        if "start_date" in properties:
            parsed_start_date, ok = _parse_optional_iso_date(properties["start_date"])
            if not ok:
                return Response(
                    {"error": "Invalid start_date format (expected YYYY-MM-DD)"}, status=status.HTTP_400_BAD_REQUEST
                )

        parsed_target_date = None
        if "target_date" in properties:
            parsed_target_date, ok = _parse_optional_iso_date(properties["target_date"])
            if not ok:
                return Response(
                    {"error": "Invalid target_date format (expected YYYY-MM-DD)"}, status=status.HTTP_400_BAD_REQUEST
                )

        target_estimate = None
        if "estimate_point" in properties:
            est_id = properties["estimate_point"]
            if est_id is not None and est_id != "":
                target_estimate = EstimatePoint.objects.filter(
                    pk=est_id,
                    project_id=project_id,
                    workspace=workspace,
                ).first()
                if not target_estimate:
                    return Response(
                        {"error": "Invalid estimate_point for this project"}, status=status.HTTP_400_BAD_REQUEST
                    )

        target_cycle = None
        if "cycle_id" in properties and properties["cycle_id"] not in (None, ""):
            target_cycle = Cycle.objects.filter(
                pk=properties["cycle_id"],
                project_id=project_id,
                workspace=workspace,
            ).first()
            if not target_cycle:
                return Response({"error": "Invalid cycle_id for this project"}, status=status.HTTP_400_BAD_REQUEST)

        valid_assignee_ids: list[str] = []
        if "assignee_ids" in properties:
            raw_assignees = properties["assignee_ids"] or []
            if not isinstance(raw_assignees, list):
                return Response({"error": "assignee_ids must be a list"}, status=status.HTTP_400_BAD_REQUEST)
            if raw_assignees:
                valid_assignee_ids = [
                    str(uid)
                    for uid in ProjectMember.objects.filter(
                        project_id=project_id,
                        member_id__in=raw_assignees,
                        is_active=True,
                    ).values_list("member_id", flat=True)
                ]

        valid_label_ids: list[str] = []
        if "label_ids" in properties:
            raw_labels = properties["label_ids"] or []
            if not isinstance(raw_labels, list):
                return Response({"error": "label_ids must be a list"}, status=status.HTTP_400_BAD_REQUEST)
            if raw_labels:
                valid_label_ids = [
                    str(lid)
                    for lid in Label.objects.filter(
                        project_id=project_id,
                        workspace=workspace,
                        pk__in=raw_labels,
                    ).values_list("id", flat=True)
                ]

        valid_module_ids: list[str] = []
        if "module_ids" in properties:
            raw_modules = properties["module_ids"] or []
            if not isinstance(raw_modules, list):
                return Response({"error": "module_ids must be a list"}, status=status.HTTP_400_BAD_REQUEST)
            if raw_modules:
                valid_module_ids = [
                    str(mid)
                    for mid in Module.objects.filter(
                        project_id=project_id,
                        workspace=workspace,
                        pk__in=raw_modules,
                    ).values_list("id", flat=True)
                ]

        # Snapshot current instances for activity logging before updating
        snapshots = {str(issue.id): json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder) for issue in issues}
        now = timezone.now()
        issue_pk_list = [issue.id for issue in issues]

        with transaction.atomic():
            scalar_fields: set[str] = set()
            for issue in issues:
                if target_state is not None:
                    issue.state = target_state
                    issue.completed_at = now if target_state.group == StateGroup.COMPLETED.value else None
                    scalar_fields.update({"state", "completed_at"})
                if "priority" in properties:
                    issue.priority = properties["priority"]
                    scalar_fields.add("priority")
                if "start_date" in properties:
                    issue.start_date = parsed_start_date
                    scalar_fields.add("start_date")
                if "target_date" in properties:
                    issue.target_date = parsed_target_date
                    scalar_fields.add("target_date")
                if "estimate_point" in properties:
                    issue.estimate_point = target_estimate
                    scalar_fields.add("estimate_point")

                issue.updated_by = request.user
                issue.updated_at = now
                scalar_fields.update({"updated_by", "updated_at"})

            Issue.objects.bulk_update(issues, list(scalar_fields), batch_size=100)

            # Assignees
            if "assignee_ids" in properties:
                mode = modes.get("assignee_ids", "add")
                if mode not in VALID_ARRAY_MODES:
                    mode = "add"
                if mode == "replace":
                    IssueAssignee.objects.filter(issue_id__in=issue_pk_list, project=project).delete()
                if mode in ("replace", "add") and valid_assignee_ids:
                    existing_pairs = {
                        (str(x), str(y))
                        for x, y in IssueAssignee.objects.filter(
                            issue_id__in=issue_pk_list,
                            assignee_id__in=valid_assignee_ids,
                        ).values_list("issue_id", "assignee_id")
                    }
                    to_create = [
                        IssueAssignee(
                            issue_id=iid,
                            assignee_id=uid,
                            project=project,
                            workspace=workspace,
                            created_by=request.user,
                            updated_by=request.user,
                        )
                        for iid in issue_pk_list
                        for uid in valid_assignee_ids
                        if (str(iid), str(uid)) not in existing_pairs
                    ]
                    if to_create:
                        IssueAssignee.objects.bulk_create(to_create, batch_size=100, ignore_conflicts=True)
                elif mode == "remove" and valid_assignee_ids:
                    IssueAssignee.objects.filter(
                        issue_id__in=issue_pk_list,
                        assignee_id__in=valid_assignee_ids,
                        project=project,
                    ).delete()

            # Labels
            if "label_ids" in properties:
                mode = modes.get("label_ids", "add")
                if mode not in VALID_ARRAY_MODES:
                    mode = "add"
                if mode == "replace":
                    IssueLabel.objects.filter(issue_id__in=issue_pk_list, project=project).delete()
                if mode in ("replace", "add") and valid_label_ids:
                    existing_pairs = {
                        (str(x), str(y))
                        for x, y in IssueLabel.objects.filter(
                            issue_id__in=issue_pk_list,
                            label_id__in=valid_label_ids,
                        ).values_list("issue_id", "label_id")
                    }
                    to_create = [
                        IssueLabel(
                            issue_id=iid,
                            label_id=lid,
                            project=project,
                            workspace=workspace,
                            created_by=request.user,
                            updated_by=request.user,
                        )
                        for iid in issue_pk_list
                        for lid in valid_label_ids
                        if (str(iid), str(lid)) not in existing_pairs
                    ]
                    if to_create:
                        IssueLabel.objects.bulk_create(to_create, batch_size=100, ignore_conflicts=True)
                elif mode == "remove" and valid_label_ids:
                    IssueLabel.objects.filter(
                        issue_id__in=issue_pk_list,
                        label_id__in=valid_label_ids,
                        project=project,
                    ).delete()

            # Cycle (single cycle per issue)
            if "cycle_id" in properties:
                CycleIssue.objects.filter(issue_id__in=issue_pk_list, project=project).delete()
                if target_cycle is not None:
                    CycleIssue.objects.bulk_create(
                        [
                            CycleIssue(
                                cycle=target_cycle,
                                issue_id=iid,
                                project=project,
                                workspace=workspace,
                                created_by=request.user,
                                updated_by=request.user,
                            )
                            for iid in issue_pk_list
                        ],
                        batch_size=100,
                        ignore_conflicts=True,
                    )

            # Modules
            if "module_ids" in properties:
                mode = modes.get("module_ids", "add")
                if mode not in VALID_ARRAY_MODES:
                    mode = "add"
                if mode == "replace":
                    ModuleIssue.objects.filter(issue_id__in=issue_pk_list, project=project).delete()
                if mode in ("replace", "add") and valid_module_ids:
                    existing_pairs = {
                        (str(x), str(y))
                        for x, y in ModuleIssue.objects.filter(
                            issue_id__in=issue_pk_list,
                            module_id__in=valid_module_ids,
                        ).values_list("issue_id", "module_id")
                    }
                    to_create = [
                        ModuleIssue(
                            module_id=mid,
                            issue_id=iid,
                            project=project,
                            workspace=workspace,
                            created_by=request.user,
                            updated_by=request.user,
                        )
                        for iid in issue_pk_list
                        for mid in valid_module_ids
                        if (str(iid), str(mid)) not in existing_pairs
                    ]
                    if to_create:
                        ModuleIssue.objects.bulk_create(to_create, batch_size=100, ignore_conflicts=True)
                elif mode == "remove" and valid_module_ids:
                    ModuleIssue.objects.filter(
                        issue_id__in=issue_pk_list,
                        module_id__in=valid_module_ids,
                        project=project,
                    ).delete()

        # Log activities asynchronously after transaction commits
        origin = base_host(request=request, is_app=True)
        epoch = int(timezone.now().timestamp())
        activity_payload = json.dumps(properties, cls=DjangoJSONEncoder)
        for issue in issues:
            issue_activity.delay(
                type="issue.activity.updated",
                requested_data=activity_payload,
                actor_id=str(request.user.id),
                issue_id=str(issue.id),
                project_id=str(project_id),
                current_instance=snapshots[str(issue.id)],
                epoch=epoch,
                notification=True,
                origin=origin,
            )

        return Response(
            {
                "updated_count": len(issues),
                "issue_ids": [str(issue.id) for issue in issues],
            },
            status=status.HTTP_200_OK,
        )


class BulkMoveIssuesEndpoint(BaseAPIView):
    """Jira-style bulk move of work items from one project to another."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        issue_ids, err = _validate_issue_ids(request.data.get("issue_ids"))
        if err is not None:
            return err

        target_project_id = request.data.get("target_project_id")
        target_state_id = request.data.get("target_state_id")

        if not target_project_id:
            return Response({"error": "target_project_id is required"}, status=status.HTTP_400_BAD_REQUEST)

        if str(target_project_id) == str(project_id):
            return Response(
                {"error": "Target project must be different from the current project"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        workspace = Workspace.objects.filter(slug=slug).first()
        if not workspace:
            return Response({"error": "Workspace not found"}, status=status.HTTP_404_NOT_FOUND)

        target_project = Project.objects.filter(
            pk=target_project_id,
            workspace=workspace,
            archived_at__isnull=True,
        ).first()
        if not target_project:
            return Response({"error": "Target project not found"}, status=status.HTTP_404_NOT_FOUND)

        has_target_access = ProjectMember.objects.filter(
            project=target_project,
            member=request.user,
            role__in=[ROLE.ADMIN.value, ROLE.MEMBER.value],
            is_active=True,
        ).exists()
        if not has_target_access:
            return Response(
                {"error": "You do not have permission to move work items into the target project"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if target_state_id:
            target_state = State.objects.filter(
                pk=target_state_id,
                project=target_project,
                is_triage=False,
            ).first()
            if not target_state:
                return Response(
                    {"error": "Invalid target_state_id for target project"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            target_state = (
                State.objects.filter(project=target_project, is_triage=False, default=True).first()
                or State.objects.filter(project=target_project, is_triage=False).first()
            )
            if not target_state:
                return Response(
                    {"error": "Target project has no valid state"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        issues = list(
            Issue.issue_objects.filter(
                workspace=workspace,
                project_id=project_id,
                pk__in=issue_ids,
            ).select_related("state", "project")
        )
        if not issues:
            return Response({"error": "No matching work items found"}, status=status.HTTP_404_NOT_FOUND)

        issue_pk_list = [issue.id for issue in issues]
        target_member_ids = set(
            ProjectMember.objects.filter(project=target_project, is_active=True).values_list("member_id", flat=True)
        )
        now = timezone.now()

        with transaction.atomic():
            # Acquire target project advisory lock for safe sequence_id allocation
            lock_key = convert_uuid_to_integer(target_project.id)
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_key])

            last_seq = (
                IssueSequence.objects.filter(project=target_project).aggregate(largest=models.Max("sequence"))[
                    "largest"
                ]
                or 0
            )

            # Remove project-scoped links (cycles, modules, labels)
            CycleIssue.objects.filter(issue_id__in=issue_pk_list).delete()
            ModuleIssue.objects.filter(issue_id__in=issue_pk_list).delete()
            IssueLabel.objects.filter(issue_id__in=issue_pk_list).delete()

            # Keep assignees & subscribers who belong to target project, remove others
            IssueAssignee.objects.filter(issue_id__in=issue_pk_list).exclude(assignee_id__in=target_member_ids).delete()
            IssueAssignee.objects.filter(issue_id__in=issue_pk_list).update(project=target_project)

            IssueSubscriber.objects.filter(issue_id__in=issue_pk_list).exclude(
                subscriber_id__in=target_member_ids
            ).delete()
            IssueSubscriber.objects.filter(issue_id__in=issue_pk_list).update(project=target_project)

            # Clear parent links pointing to issues outside the moved batch
            moved_set = set(issue_pk_list)
            new_sequences = []
            for offset, issue in enumerate(issues, start=1):
                next_seq = last_seq + offset
                issue.project = target_project
                issue.state = target_state
                issue.sequence_id = next_seq
                issue.estimate_point = None
                if issue.parent_id and issue.parent_id not in moved_set:
                    issue.parent = None
                issue.completed_at = now if target_state.group == StateGroup.COMPLETED.value else None
                issue.updated_by = request.user
                issue.updated_at = now
                new_sequences.append(
                    IssueSequence(
                        issue=issue,
                        sequence=next_seq,
                        project=target_project,
                        workspace=workspace,
                    )
                )

            Issue.objects.bulk_update(
                issues,
                [
                    "project",
                    "state",
                    "sequence_id",
                    "estimate_point",
                    "parent",
                    "completed_at",
                    "updated_by",
                    "updated_at",
                ],
                batch_size=100,
            )
            IssueSequence.objects.bulk_create(new_sequences, batch_size=100)

        return Response(
            {
                "moved_count": len(issues),
                "target_project_id": str(target_project.id),
                "target_state_id": str(target_state.id),
                "moved_issue_ids": [str(issue.id) for issue in issues],
            },
            status=status.HTTP_200_OK,
        )


class BulkSubscribeIssuesEndpoint(BaseAPIView):
    """Jira-style bulk watch / stop watching work items for the current user."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        issue_ids, err = _validate_issue_ids(request.data.get("issue_ids"))
        if err is not None:
            return err

        action = str(request.data.get("action") or "subscribe").strip().lower()
        if action not in ("subscribe", "unsubscribe"):
            return Response(
                {"error": "action must be 'subscribe' or 'unsubscribe'"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        issues = list(
            Issue.issue_objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                pk__in=issue_ids,
            ).select_related("project", "workspace")
        )
        if not issues:
            return Response({"error": "No matching work items found"}, status=status.HTTP_404_NOT_FOUND)

        issue_pk_list = [issue.id for issue in issues]
        project = issues[0].project
        workspace = issues[0].workspace

        if action == "unsubscribe":
            IssueSubscriber.objects.filter(
                issue_id__in=issue_pk_list,
                subscriber=request.user,
                project=project,
            ).delete()
        else:
            existing_issue_ids = set(
                IssueSubscriber.objects.filter(
                    issue_id__in=issue_pk_list,
                    subscriber=request.user,
                ).values_list("issue_id", flat=True)
            )
            to_create = [
                IssueSubscriber(
                    issue_id=iid,
                    subscriber=request.user,
                    project=project,
                    workspace=workspace,
                    created_by=request.user,
                    updated_by=request.user,
                )
                for iid in issue_pk_list
                if iid not in existing_issue_ids
            ]
            if to_create:
                IssueSubscriber.objects.bulk_create(to_create, batch_size=100, ignore_conflicts=True)

        return Response(
            {
                "action": action,
                "count": len(issues),
                "issue_ids": [str(issue.id) for issue in issues],
            },
            status=status.HTTP_200_OK,
        )
