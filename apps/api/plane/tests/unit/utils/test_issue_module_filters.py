# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Rich-filter ``module_id`` lookups, including ``None`` for work items without a module."""

import pytest
from django.utils import timezone

from plane.db.models import Issue, Module, ModuleIssue, Project, ProjectMember
from plane.utils.filters.filterset import IssueFilterSet


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Module Filter Project",
        identifier="MFP",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def modules(db, project):
    return {
        "a": Module.objects.create(name="A", project=project, workspace=project.workspace),
        "b": Module.objects.create(name="B", project=project, workspace=project.workspace),
    }


@pytest.fixture
def issues(db, project, modules, create_user):
    def issue(name, *module_keys):
        obj = Issue.objects.create(name=name, project=project, workspace=project.workspace, created_by=create_user)
        for key in module_keys:
            ModuleIssue.objects.create(issue=obj, module=modules[key], project=project, workspace=project.workspace)
        return obj

    created = {
        "in_a": issue("in_a", "a"),
        "in_b": issue("in_b", "b"),
        "in_a_and_b": issue("in_a_and_b", "a", "b"),
        "no_module": issue("no_module"),
        "removed_from_a": issue("removed_from_a", "a"),
        "removed_from_a_and_b": issue("removed_from_a_and_b", "a", "b"),
    }
    # Removing a work item from a module soft-deletes the link row.
    ModuleIssue.objects.filter(issue__in=[created["removed_from_a"], created["removed_from_a_and_b"]]).update(
        deleted_at=timezone.now()
    )
    return created


WITHOUT_MODULE = {"no_module", "removed_from_a", "removed_from_a_and_b"}


def _filter(project, data):
    qs = Issue.objects.filter(project=project)
    fs = IssueFilterSet(data=data, queryset=qs)
    assert fs.is_valid(), fs.errors
    names = list(fs.qs.values_list("name", flat=True))
    # A set would hide duplicate rows; the filter must return every work item once.
    assert len(names) == len(set(names)), names
    return set(names)


@pytest.mark.unit
class TestModuleFilter:
    def test_exact_module(self, project, modules, issues):
        assert _filter(project, {"module_id": str(modules["a"].id)}) == {"in_a", "in_a_and_b"}

    def test_in_modules(self, project, modules, issues):
        value = f"{modules['a'].id},{modules['b'].id}"
        assert _filter(project, {"module_id__in": value}) == {"in_a", "in_b", "in_a_and_b"}

    def test_exact_none_returns_items_without_active_module(self, project, issues):
        assert _filter(project, {"module_id": "None"}) == WITHOUT_MODULE
        assert _filter(project, {"module_id__exact": "None"}) == WITHOUT_MODULE

    def test_in_none_only(self, project, issues):
        assert _filter(project, {"module_id__in": "None"}) == WITHOUT_MODULE

    def test_in_none_or_module(self, project, modules, issues):
        value = f"None,{modules['b'].id}"
        assert _filter(project, {"module_id__in": value}) == {"in_b", "in_a_and_b"} | WITHOUT_MODULE

    def test_deleted_module_counts_as_no_module(self, project, modules, issues):
        Module.objects.filter(pk=modules["b"].pk).update(deleted_at=timezone.now())
        assert _filter(project, {"module_id": "None"}) == {"in_b"} | WITHOUT_MODULE

    def test_archived_module_counts_as_no_module(self, project, modules, issues):
        # The work item's Module property hides archived modules, so the filter does too.
        Module.objects.filter(pk=modules["b"].pk).update(archived_at=timezone.now())
        assert _filter(project, {"module_id": "None"}) == {"in_b"} | WITHOUT_MODULE

    def test_invalid_value_is_rejected(self, project, issues):
        fs = IssueFilterSet(data={"module_id__in": "None,not-a-uuid"}, queryset=Issue.objects.filter(project=project))
        assert not fs.is_valid()
