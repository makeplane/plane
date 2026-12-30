# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""External API cycle and module totals follow the restricted-guest rule.

A guest of a project without ``guest_view_all_features`` only sees the work items they created, so the
counts, estimate totals and progress snapshot of its cycles and modules only cover those work items.
Everyone else sees every work item, as before.
"""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    Cycle,
    CycleIssue,
    Estimate,
    EstimatePoint,
    Issue,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)

SNAPSHOT = {"total_issues": 2, "completed_issues": 1, "distribution": {"labels": [{"label_name": "Roadmap"}]}}


def add_user(project, role, name):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"{name}-{unique}@plane.so", username=f"{name}_{unique}")
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, workspace=project.workspace, role=role)
    return user


@pytest.fixture
def setup(db, workspace, create_user):
    """A cycle, an archived cycle, a module and an archived module, each holding a completed 5-point work
    item the member created and an open 1-point work item the guest created."""
    project = Project.objects.create(name="Launch", identifier="LNCH", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    member = add_user(project, 15, "member")
    guest = add_user(project, 5, "guest")
    Project.objects.filter(id=project.id).update(guest_view_all_features=False)
    estimate = Estimate.objects.create(name="Points", type="points", project=project, workspace=workspace)

    now = timezone.now()
    common = {"project": project, "workspace": workspace}
    cycle = Cycle.objects.create(name="Sprint", owned_by=member, progress_snapshot=SNAPSHOT, **common)
    archived_cycle = Cycle.objects.create(
        name="Old sprint", owned_by=member, progress_snapshot=SNAPSHOT, archived_at=now, **common
    )
    module = Module.objects.create(name="Release", **common)
    archived_module = Module.objects.create(name="Beta", archived_at=now, **common)

    for name, creator, group, points in (("Hiring plan", member, "completed", 5), ("Guest note", guest, "backlog", 1)):
        state = State.objects.create(name=group, group=group, **common)
        point = EstimatePoint.objects.create(estimate=estimate, key=points, value=str(points), **common)
        issue = Issue.objects.create(name=name, state=state, estimate_point=point, **common)
        # save() takes created_by from the request user, and there is none here
        Issue.objects.filter(id=issue.id).update(created_by=creator)
        for each in (cycle, archived_cycle):
            CycleIssue.objects.create(cycle=each, issue=issue, **common)
        for each in (module, archived_module):
            ModuleIssue.objects.create(module=each, issue=issue, **common)
    return SimpleNamespace(
        project=project,
        member=member,
        guest=guest,
        cycle=cycle,
        archived_cycle=archived_cycle,
        module=module,
        archived_module=archived_module,
    )


def getter(user, s):
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=APIToken.objects.create(user=user, label="Test").token)
    url = f"/api/v1/workspaces/{s.project.workspace.slug}/projects/{s.project.id}"

    def get(path, obj):
        response = client.get(f"{url}/{path}")
        assert response.status_code == 200, response.data
        if "results" not in response.data:
            return response.data
        return next(item for item in response.data["results"] if str(item["id"]) == str(obj.id))

    return get


def totals(user, s):
    """What each external API cycle and module endpoint a project guest may read reports to ``user``."""
    get = getter(user, s)
    cycles = get("cycles/", s.cycle)
    cycle = get(f"cycles/{s.cycle.id}/", s.cycle)
    cycles_lite = get("cycles-lite/", s.cycle)
    modules = get("modules/", s.module)
    return {
        "cycles": (cycles["total_issues"], cycles["completed_issues"], cycles["progress_snapshot"]),
        "cycle": (cycle["total_issues"], cycle["completed_issues"], cycle["progress_snapshot"]),
        "cycles lite": cycles_lite["progress_snapshot"],
        "modules": (modules["total_issues"], modules["completed_issues"]),
    }


def admin_member_totals(user, s):
    """What module detail and the archived lists report to ``user``. They refuse a project guest, but let
    in a workspace admin who is a guest of the project."""
    get = getter(user, s)
    archived_cycles = get("archived-cycles/", s.archived_cycle)
    module = get(f"modules/{s.module.id}/", s.module)
    archived_modules = get("archived-modules/", s.archived_module)
    return {
        "archived cycles": (
            archived_cycles["completed_issues"],
            archived_cycles["total_estimates"],
            archived_cycles["progress_snapshot"],
        ),
        "module": (module["total_issues"], module["completed_issues"]),
        "archived modules": (archived_modules["total_issues"], archived_modules["completed_issues"]),
    }


@pytest.mark.contract
@pytest.mark.django_db
class TestExternalApiCycleModuleTotalsRestrictedGuest:
    def test_restricted_guest_gets_totals_over_their_own_work_items(self, setup):
        assert totals(setup.guest, setup) == {
            "cycles": (1, 0, {}),
            "cycle": (1, 0, {}),
            "cycles lite": {},
            "modules": (1, 0),
        }

    def test_workspace_admin_who_is_a_restricted_guest_gets_totals_over_their_own_work_items(self, setup):
        WorkspaceMember.objects.filter(member=setup.guest).update(role=20)
        assert admin_member_totals(setup.guest, setup) == {
            "archived cycles": (0, 1, {}),
            "module": (1, 0),
            "archived modules": (1, 0),
        }

    def test_member_and_unrestricted_guest_get_totals_over_every_work_item(self, setup, create_user):
        expected = {
            "cycles": (2, 1, SNAPSHOT),
            "cycle": (2, 1, SNAPSHOT),
            "cycles lite": SNAPSHOT,
            "modules": (2, 1),
        }
        for user in (setup.member, create_user):
            assert totals(user, setup) == expected
            assert admin_member_totals(user, setup) == {
                "archived cycles": (1, 6, SNAPSHOT),
                "module": (2, 1),
                "archived modules": (2, 1),
            }
        Project.objects.filter(id=setup.project.id).update(guest_view_all_features=True)
        assert totals(setup.guest, setup) == expected
