# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone

from plane.db.models import Cycle, CycleIssue, Issue, IssueAssignee, Project, ProjectMember
from plane.utils.filters.filter_backend import ComplexFilterBackend
from plane.utils.filters.filterset import IssueFilterSet


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Cycle Filter Project",
        identifier="CFP",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def cycles(db, project, create_user):
    return {
        "a": Cycle.objects.create(
            name="Cycle A",
            project=project,
            workspace=project.workspace,
            owned_by=create_user,
            created_by=create_user,
        ),
        "b": Cycle.objects.create(
            name="Cycle B",
            project=project,
            workspace=project.workspace,
            owned_by=create_user,
            created_by=create_user,
        ),
    }


def _link(project, cycle, issue, create_user, deleted_at=None):
    return CycleIssue.objects.create(
        project=project,
        workspace=project.workspace,
        cycle=cycle,
        issue=issue,
        created_by=create_user,
        deleted_at=deleted_at,
    )


@pytest.fixture
def issues(db, project, cycles, create_user):
    def make(name):
        return Issue.objects.create(
            name=name,
            project=project,
            workspace=project.workspace,
            created_by=create_user,
        )

    items = {
        "none": make("none"),
        "removed": make("removed"),
        "removed_twice": make("removed_twice"),
        "in_a": make("in_a"),
        "in_a_with_stale": make("in_a_with_stale"),
        "in_b": make("in_b"),
    }
    now = timezone.now()
    _link(project, cycles["a"], items["removed"], create_user, deleted_at=now)
    _link(project, cycles["a"], items["removed_twice"], create_user, deleted_at=now)
    _link(project, cycles["b"], items["removed_twice"], create_user, deleted_at=now)
    _link(project, cycles["a"], items["in_a"], create_user)
    _link(project, cycles["a"], items["in_a_with_stale"], create_user)
    _link(project, cycles["b"], items["in_a_with_stale"], create_user, deleted_at=now)
    _link(project, cycles["b"], items["in_b"], create_user)
    return items


def _filter_list(project, data):
    qs = Issue.objects.filter(project=project)
    fs = IssueFilterSet(data=data, queryset=qs)
    assert fs.is_valid(), fs.errors
    return sorted(fs.qs.values_list("name", flat=True))


WITHOUT_CYCLE = {"none", "removed", "removed_twice"}


class _IssueFilterView:
    filterset_class = IssueFilterSet


@pytest.mark.unit
class TestIssueCycleFilters:
    def test_filter_by_cycle_id(self, project, cycles, issues):
        assert _filter_list(project, {"cycle_id": str(cycles["a"].id)}) == ["in_a", "in_a_with_stale"]
        assert _filter_list(project, {"cycle_id__exact": str(cycles["b"].id)}) == ["in_b"]
        assert _filter_list(project, {"cycle_id__in": f"{cycles['a'].id},{cycles['b'].id}"}) == [
            "in_a",
            "in_a_with_stale",
            "in_b",
        ]

    @pytest.mark.parametrize("key", ["cycle_id", "cycle_id__exact", "cycle_id__in"])
    def test_none_matches_issues_without_cycle_without_duplicates(self, project, issues, key):
        assert _filter_list(project, {key: "None"}) == sorted(WITHOUT_CYCLE)

    @pytest.mark.parametrize("order", ["none_first", "id_first"])
    def test_none_combined_with_cycle_id_has_no_duplicates(self, project, cycles, issues, order):
        cid = str(cycles["a"].id)
        value = f"None,{cid}" if order == "none_first" else f"{cid},None"
        expected = sorted(WITHOUT_CYCLE | {"in_a", "in_a_with_stale"})
        assert _filter_list(project, {"cycle_id__in": value}) == expected

    def test_complex_filter_backend_handles_issue_8936_payload(self, project, cycles, issues, create_user):
        IssueAssignee.objects.create(
            project=project,
            workspace=project.workspace,
            issue=issues["none"],
            assignee=create_user,
            created_by=create_user,
        )
        IssueAssignee.objects.create(
            project=project,
            workspace=project.workspace,
            issue=issues["removed_twice"],
            assignee=create_user,
            created_by=create_user,
        )
        IssueAssignee.objects.create(
            project=project,
            workspace=project.workspace,
            issue=issues["in_a"],
            assignee=create_user,
            created_by=create_user,
        )

        # Matches the exact rich_filters payload reported in makeplane/plane#8936
        payload = {
            "and": [
                {"project_id__in": str(project.id)},
                {
                    "and": [
                        {"cycle_id__in": "None"},
                        {"assignee_id__in": str(create_user.id)},
                    ]
                },
            ]
        }
        qs = Issue.objects.filter(workspace=project.workspace)
        filtered = ComplexFilterBackend().filter_queryset(None, qs, _IssueFilterView, filter_data=payload)
        assert sorted(filtered.values_list("name", flat=True)) == ["none", "removed_twice"]

    def test_deleted_cycle_counts_as_no_cycle(self, project, cycles, issues):
        Cycle.objects.filter(pk=cycles["b"].pk).update(deleted_at=timezone.now())
        assert _filter_list(project, {"cycle_id": "None"}) == sorted(WITHOUT_CYCLE | {"in_b"})
        assert _filter_list(project, {"cycle_id": str(cycles["b"].id)}) == []

    def test_archived_cycle_still_counts_as_assigned(self, project, cycles, issues):
        # Legacy filter_cycle and issue cycle_id annotations do not exclude archived cycles.
        Cycle.objects.filter(pk=cycles["b"].pk).update(archived_at=timezone.now())
        assert _filter_list(project, {"cycle_id": "None"}) == sorted(WITHOUT_CYCLE)
        assert _filter_list(project, {"cycle_id": str(cycles["b"].id)}) == ["in_b"]

    @pytest.mark.parametrize(
        "data",
        [
            {"cycle_id": "not-a-uuid"},
            {"cycle_id__in": "None,not-a-uuid"},
        ],
    )
    def test_invalid_value_is_rejected(self, project, issues, data):
        fs = IssueFilterSet(data=data, queryset=Issue.objects.filter(project=project))
        assert not fs.is_valid()
