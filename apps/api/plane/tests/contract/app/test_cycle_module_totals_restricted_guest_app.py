# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Cycle and module totals follow the restricted-guest rule.

A guest of a project without ``guest_view_all_features`` only sees the work items they created, so the
counts, assignee and label distributions, estimate totals, burndown and progress snapshot of its cycles
and modules only cover those work items. Everyone else sees every work item, as before.
"""

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    Estimate,
    EstimatePoint,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


def add_user(project, role, name):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"{name}-{unique}@plane.so", username=f"{name}_{unique}", display_name=name)
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, workspace=project.workspace, role=role)
    return user


@pytest.fixture
def setup(db, workspace, create_user):
    """A cycle, a module and an archived module, each holding a completed 5-point work item the member
    created and assigned to themselves, and an open 1-point work item the guest created."""
    project = Project.objects.create(name="Launch", identifier="LNCH", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    member = add_user(project, 15, "member")
    guest = add_user(project, 5, "guest")
    estimate = Estimate.objects.create(name="Points", type="points", project=project, workspace=workspace)
    Project.objects.filter(id=project.id).update(estimate=estimate, guest_view_all_features=False)

    now = timezone.now()
    dates = {"start_date": now.date() - timedelta(days=2), "target_date": now.date() + timedelta(days=2)}
    cycle = Cycle.objects.create(
        name="Sprint",
        project=project,
        workspace=workspace,
        start_date=now - timedelta(days=2),
        end_date=now + timedelta(days=2),
        owned_by=member,
    )
    module = Module.objects.create(name="Release", project=project, workspace=workspace, **dates)
    archived_module = Module.objects.create(name="Beta", project=project, workspace=workspace, archived_at=now, **dates)

    work_items = (
        ("Hiring plan", member, "completed", 5, "Roadmap"),
        ("Guest note", guest, "unstarted", 1, "Notes"),
    )
    for name, creator, group, points, label in work_items:
        state = State.objects.create(name=group, group=group, project=project, workspace=workspace)
        point = EstimatePoint.objects.create(
            estimate=estimate, key=points, value=str(points), project=project, workspace=workspace
        )
        issue = Issue.objects.create(name=name, project=project, workspace=workspace, state=state, estimate_point=point)
        # save() takes created_by from the request user, and there is none here
        Issue.objects.filter(id=issue.id).update(created_by=creator)
        label = Label.objects.create(name=label, project=project, workspace=workspace)
        IssueLabel.objects.create(issue=issue, label=label, project=project, workspace=workspace)
        CycleIssue.objects.create(cycle=cycle, issue=issue, project=project, workspace=workspace)
        for each in (module, archived_module):
            ModuleIssue.objects.create(module=each, issue=issue, project=project, workspace=workspace)
    hidden = Issue.objects.get(name="Hiring plan")
    IssueAssignee.objects.create(issue=hidden, assignee=member, project=project, workspace=workspace)
    # A sub-work item of the guest's work item, so sub-work item counts differ too
    Issue.objects.filter(id=hidden.id).update(parent=Issue.objects.get(name="Guest note"))
    return SimpleNamespace(
        project=project, member=member, guest=guest, cycle=cycle, module=module, archived_module=archived_module
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def row(response, obj):
    assert response.status_code == 200, response.data
    return next(item for item in response.data if str(item["id"]) == str(obj.id))


def distribution(data):
    """Assignee names, label names and the lowest and highest points of the burndown chart."""
    chart = [value for value in data["completion_chart"].values() if value is not None]
    return (
        sorted(item["display_name"] for item in data["assignees"] if item["display_name"]),
        sorted(item["label_name"] for item in data["labels"] if item["label_name"]),
        min(chart),
        max(chart),
    )


def totals(user, s):
    """What each cycle and module endpoint a project guest may read reports to ``user``."""
    client = client_for(user)
    workspace_url = f"/api/workspaces/{s.project.workspace.slug}"
    project_url = f"{workspace_url}/projects/{s.project.id}"
    cycle_url = f"{project_url}/cycles/{s.cycle.id}"

    cycle = row(client.get(f"{project_url}/cycles/"), s.cycle)
    progress = client.get(f"{cycle_url}/progress/").data
    module = row(client.get(f"{project_url}/modules/"), s.module)
    workspace_cycle = row(client.get(f"{workspace_url}/cycles/"), s.cycle)
    workspace_module = row(client.get(f"{workspace_url}/modules/"), s.module)
    return {
        "cycle list": (cycle["total_issues"], cycle["completed_issues"], len(cycle["assignee_ids"])),
        "cycle progress": (progress["total_issues"], progress["completed_issues"], progress["total_estimate_points"]),
        "cycle analytics": distribution(client.get(f"{cycle_url}/analytics/?type=issues").data),
        "cycle analytics points": distribution(client.get(f"{cycle_url}/analytics/?type=points").data),
        "module list": (module["total_issues"], module["completed_issues"], module["total_estimate_points"]),
        "workspace cycles": (workspace_cycle["total_issues"], workspace_cycle["completed_issues"]),
        "workspace modules": (workspace_module["total_issues"], workspace_module["completed_issues"]),
    }


def archived_module_totals(user, s):
    """What the archived module list and detail report to ``user``. Like module detail, they refuse a
    project guest, but let in a workspace admin who is a guest of the project."""
    client = client_for(user)
    project_url = f"/api/workspaces/{s.project.workspace.slug}/projects/{s.project.id}"
    archived = row(client.get(f"{project_url}/archived-modules/"), s.archived_module)
    archived_detail = client.get(f"{project_url}/archived-modules/{s.archived_module.id}/").data
    return {
        "archived module list": (archived["total_issues"], archived["completed_issues"]),
        "archived module": (
            archived_detail["total_issues"],
            archived_detail["completed_issues"],
            archived_detail["total_estimate_points"],
            archived_detail["sub_issues"],
        ),
        "archived module analytics": distribution(archived_detail["distribution"]),
        "archived module analytics points": distribution(archived_detail["estimate_distribution"]),
    }


ONLY_GUEST_WORK_ITEM = {
    "cycle list": (1, 0, 0),
    "cycle progress": (1, 0, 1.0),
    "cycle analytics": ([], ["Notes"], 1, 1),
    "cycle analytics points": ([], ["Notes"], 1.0, 1.0),
    "module list": (1, 0, 1.0),
    "workspace cycles": (1, 0),
    "workspace modules": (1, 0),
}

ARCHIVED_MODULE_ONLY_GUEST_WORK_ITEM = {
    "archived module list": (1, 0),
    "archived module": (1, 0, 1.0, 0),
    "archived module analytics": ([], ["Notes"], 1, 1),
    "archived module analytics points": ([], ["Notes"], 1.0, 1.0),
}

EVERY_WORK_ITEM = {
    "cycle list": (2, 1, 1),
    "cycle progress": (2, 1, 6.0),
    "cycle analytics": (["member"], ["Notes", "Roadmap"], 1, 2),
    "cycle analytics points": (["member"], ["Notes", "Roadmap"], 1.0, 6.0),
    "module list": (2, 1, 6.0),
    "workspace cycles": (2, 1),
    "workspace modules": (2, 1),
}

ARCHIVED_MODULE_EVERY_WORK_ITEM = {
    "archived module list": (2, 1),
    "archived module": (2, 1, 6.0, 1),
    "archived module analytics": (["member"], ["Notes", "Roadmap"], 1, 2),
    "archived module analytics points": (["member"], ["Notes", "Roadmap"], 1.0, 6.0),
}

SNAPSHOT = {
    "total_issues": 2,
    "completed_issues": 1,
    "unstarted_issues": 1,
    "distribution": {
        "assignees": [{"display_name": "member", "total_issues": 1}],
        "labels": [{"label_name": "Roadmap", "total_issues": 1}],
        "completion_chart": {},
    },
}


@pytest.mark.contract
@pytest.mark.django_db
class TestCycleModuleTotalsRestrictedGuest:
    def test_restricted_guest_gets_totals_over_their_own_work_items(self, setup):
        assert totals(setup.guest, setup) == ONLY_GUEST_WORK_ITEM

    def test_member_and_unrestricted_guest_get_totals_over_every_work_item(self, setup, create_user):
        for user in (setup.member, create_user):
            assert totals(user, setup) == EVERY_WORK_ITEM
            assert archived_module_totals(user, setup) == ARCHIVED_MODULE_EVERY_WORK_ITEM
        Project.objects.filter(id=setup.project.id).update(guest_view_all_features=True)
        assert totals(setup.guest, setup) == EVERY_WORK_ITEM

    def test_restricted_guest_gets_live_totals_instead_of_the_progress_snapshot(self, setup):
        Cycle.objects.filter(id=setup.cycle.id).update(progress_snapshot=SNAPSHOT)
        workspace_url = f"/api/workspaces/{setup.project.workspace.slug}"
        project_url = f"{workspace_url}/projects/{setup.project.id}"
        cycle_url = f"{project_url}/cycles/{setup.cycle.id}"

        def snapshot_view(user):
            client = client_for(user)
            analytics = client.get(f"{cycle_url}/analytics/?type=issues").data
            return {
                "cycle list": row(client.get(f"{project_url}/cycles/"), setup.cycle)["progress_snapshot"],
                "workspace cycles": row(client.get(f"{workspace_url}/cycles/"), setup.cycle)["progress_snapshot"],
                "progress": client.get(f"{cycle_url}/progress/").data["total_issues"],
                "analytics labels": [item["label_name"] for item in analytics["labels"]],
            }

        assert snapshot_view(setup.guest) == {
            "cycle list": {},
            "workspace cycles": {},
            "progress": 1,
            "analytics labels": ["Notes"],
        }
        assert snapshot_view(setup.member) == {
            "cycle list": SNAPSHOT,
            "workspace cycles": SNAPSHOT,
            "progress": 2,
            "analytics labels": ["Roadmap"],
        }

    def test_detail_totals_match_for_a_workspace_admin_who_is_a_restricted_guest(self, setup):
        """Cycle and module detail and archived modules are admin/member endpoints, but they also let in a
        workspace admin who is a guest of the project; their totals, distributions and burndown must then all
        cover the same work items."""
        WorkspaceMember.objects.filter(member=setup.guest).update(role=20)
        Cycle.objects.filter(id=setup.cycle.id).update(progress_snapshot=SNAPSHOT)
        client = client_for(setup.guest)
        project_url = f"/api/workspaces/{setup.project.workspace.slug}/projects/{setup.project.id}"
        cycle = client.get(f"{project_url}/cycles/{setup.cycle.id}/").data
        module = client.get(f"{project_url}/modules/{setup.module.id}/").data

        assert (cycle["total_issues"], cycle["sub_issues"], cycle["progress_snapshot"]) == (1, 0, {})
        updated = client.patch(f"{project_url}/cycles/{setup.cycle.id}/", {"name": "Sprint 2"}, format="json")
        assert (updated.status_code, updated.data["total_issues"], updated.data["progress_snapshot"]) == (200, 1, {})
        assert (module["total_issues"], module["sub_issues"]) == (1, 0)
        assert distribution(module["distribution"]) == ([], ["Notes"], 1, 1)
        assert distribution(module["estimate_distribution"]) == ([], ["Notes"], 1.0, 1.0)
        assert archived_module_totals(setup.guest, setup) == ARCHIVED_MODULE_ONLY_GUEST_WORK_ITEM
