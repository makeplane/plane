# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Archived cycles do not count work items that were removed from them.

Removing a work item from a cycle soft-deletes its ``CycleIssue`` row, so the archived cycle list and
detail must skip those rows the way the live cycle list does.
"""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)

GROUPS = ("completed", "cancelled", "started", "unstarted", "backlog")
COUNT_FIELDS = tuple(f"{group}_issues" for group in GROUPS)


def add_member(project, name):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"{name}-{unique}@plane.so", username=f"{name}_{unique}", display_name=name)
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, workspace=project.workspace, role=15)
    return user


class Board:
    """A project with one archived cycle and helpers to fill it with work items."""

    def __init__(self, workspace, owner, client):
        self.workspace = workspace
        self.client = client
        self.project = Project.objects.create(name="Launch", identifier="LNCH", workspace=workspace)
        ProjectMember.objects.create(project=self.project, member=owner, workspace=workspace, role=20)
        self.owner = owner
        self.states = {
            group: State.objects.create(name=group, group=group, project=self.project, workspace=workspace)
            for group in GROUPS
        }
        self.cycle = self.new_cycle("Sprint")
        self.base = f"/api/workspaces/{workspace.slug}/projects/{self.project.id}"

    def new_cycle(self, name, **extra):
        now = timezone.now()
        return Cycle.objects.create(
            name=name,
            project=self.project,
            workspace=self.workspace,
            start_date=now - timedelta(days=10),
            end_date=now + timedelta(days=10),
            owned_by=self.owner,
            **extra,
        )

    def new_issue(self, name, group="unstarted", cycle=None, **extra):
        issue = Issue.objects.create(
            name=name, project=self.project, workspace=self.workspace, state=self.states[group], **extra
        )
        CycleIssue.objects.create(
            cycle=cycle or self.cycle, issue=issue, project=self.project, workspace=self.workspace
        )
        return issue

    def remove_from_cycle(self, issue, cycle=None):
        response = self.client.delete(f"{self.base}/cycles/{(cycle or self.cycle).id}/cycle-issues/{issue.id}/")
        assert response.status_code == 204

    def add_to_cycle(self, issue, cycle):
        response = self.client.post(
            f"{self.base}/cycles/{cycle.id}/cycle-issues/", {"issues": [str(issue.id)]}, format="json"
        )
        assert response.status_code == 201

    def archive(self, cycle=None):
        Cycle.objects.filter(id=(cycle or self.cycle).id).update(archived_at=timezone.now())

    def archived_list(self, cycle=None):
        response = self.client.get(f"{self.base}/archived-cycles/")
        assert response.status_code == 200, response.data
        return next(item for item in response.data if str(item["id"]) == str((cycle or self.cycle).id))

    def archived_detail(self, cycle=None):
        response = self.client.get(f"{self.base}/archived-cycles/{(cycle or self.cycle).id}/")
        assert response.status_code == 200, response.data
        return response.data

    def live_list(self, cycle):
        response = self.client.get(f"{self.base}/cycles/?cycle_view=all")
        assert response.status_code == 200, response.data
        return next(item for item in response.data if str(item["id"]) == str(cycle.id))


@pytest.fixture
def board(db, workspace, create_user, session_client, mock_celery):
    return Board(workspace, create_user, session_client)


def counts(data, fields=("total_issues", *COUNT_FIELDS)):
    return {field: data[field] for field in fields}


def expected(total=0, **groups):
    return {"total_issues": total, **{field: groups.get(field, 0) for field in COUNT_FIELDS}}


def assert_counts(board, want, cycle=None):
    assert counts(board.archived_list(cycle)) == want
    assert counts(board.archived_detail(cycle)) == want


@pytest.mark.contract
@pytest.mark.parametrize("group", GROUPS)
def test_removed_work_item_is_not_counted(board, group):
    board.new_issue("kept", group)
    removed = board.new_issue("removed", group)
    board.remove_from_cycle(removed)
    board.archive()

    assert_counts(board, expected(1, **{f"{group}_issues": 1}))


@pytest.mark.contract
def test_archived_counts_match_the_live_list_before_archiving(board):
    for group in GROUPS:
        board.new_issue(f"kept {group}", group)
        board.remove_from_cycle(board.new_issue(f"removed {group}", group))
    # The live list only reports the total and the completed and cancelled counts
    shared = ("total_issues", "completed_issues", "cancelled_issues")
    live = counts(board.live_list(board.cycle), shared)
    board.archive()

    assert live == {"total_issues": 5, "completed_issues": 1, "cancelled_issues": 1}
    assert counts(board.archived_list(), shared) == live
    assert counts(board.archived_detail(), shared) == live


@pytest.mark.contract
def test_work_item_removed_and_added_back_is_counted_once(board):
    issue = board.new_issue("back and forth", "started")
    board.remove_from_cycle(issue)
    board.add_to_cycle(issue, board.cycle)
    board.archive()

    assert CycleIssue.all_objects.filter(cycle=board.cycle, issue=issue).count() == 2
    assert_counts(board, expected(1, started_issues=1))


@pytest.mark.contract
def test_work_item_removed_then_added_to_another_cycle_is_not_counted_in_the_old_one(board):
    other = board.new_cycle("Next")
    issue = board.new_issue("moved on", "started")
    board.remove_from_cycle(issue)
    board.add_to_cycle(issue, other)
    board.archive()

    assert_counts(board, expected())
    assert board.live_list(other)["total_issues"] == 1


@pytest.mark.contract
def test_work_item_moved_to_another_cycle_is_not_counted_in_the_old_one(board):
    other = board.new_cycle("Next")
    issue = board.new_issue("moved on", "started")
    board.add_to_cycle(issue, other)
    board.archive()

    assert CycleIssue.all_objects.filter(issue=issue).count() == 1
    assert_counts(board, expected())


@pytest.mark.contract
def test_work_items_that_were_never_counted_stay_out(board):
    board.new_issue("kept", "unstarted")
    board.new_issue("archived", "unstarted", archived_at=timezone.now())
    board.new_issue("draft", "unstarted", is_draft=True)
    board.new_issue("deleted", "unstarted").delete()
    board.archive()

    assert_counts(board, expected(1, unstarted_issues=1))


@pytest.mark.contract
def test_removed_work_item_is_not_counted_when_the_cycle_has_a_progress_snapshot(board):
    snapshot = {"total_issues": 7, "completed_issues": 3}
    Cycle.objects.filter(id=board.cycle.id).update(progress_snapshot=snapshot)
    board.new_issue("kept", "completed")
    board.remove_from_cycle(board.new_issue("removed", "completed"))
    board.archive()

    assert_counts(board, expected(1, completed_issues=1))
    assert board.archived_list()["progress_snapshot"] == snapshot
    assert board.archived_detail()["progress_snapshot"] == snapshot


@pytest.mark.contract
def test_empty_archived_cycle_has_zero_counts(board):
    board.remove_from_cycle(board.new_issue("only one"))
    board.archive()

    assert_counts(board, expected())


@pytest.mark.contract
def test_assignee_of_a_removed_work_item_is_not_listed(board):
    alice = add_member(board.project, "alice")
    bob = add_member(board.project, "bob")
    gone = board.new_issue("removed")
    kept = board.new_issue("kept")
    for issue, user in ((gone, alice), (kept, bob)):
        IssueAssignee.objects.create(issue=issue, assignee=user, project=board.project, workspace=board.workspace)
    board.remove_from_cycle(gone)
    board.archive()

    assert board.archived_list()["assignee_ids"] == [bob.id]


@pytest.mark.contract
def test_assignee_on_a_removed_and_a_kept_work_item_is_listed_once(board):
    alice = add_member(board.project, "alice")
    gone = board.new_issue("removed")
    kept = board.new_issue("kept")
    for issue in (gone, kept):
        IssueAssignee.objects.create(issue=issue, assignee=alice, project=board.project, workspace=board.workspace)
    board.remove_from_cycle(gone)
    board.archive()

    assert board.archived_list()["assignee_ids"] == [alice.id]


@pytest.mark.contract
def test_unassigned_user_is_not_listed(board):
    alice = add_member(board.project, "alice")
    issue = board.new_issue("kept")
    IssueAssignee.objects.create(issue=issue, assignee=alice, project=board.project, workspace=board.workspace)
    IssueAssignee.objects.filter(issue=issue, assignee=alice).delete()
    board.archive()

    assert board.archived_list()["assignee_ids"] == []


@pytest.mark.contract
def test_assignee_of_a_deleted_work_item_is_not_listed(board):
    alice = add_member(board.project, "alice")
    issue = board.new_issue("deleted")
    IssueAssignee.objects.create(issue=issue, assignee=alice, project=board.project, workspace=board.workspace)
    issue.delete()
    board.archive()

    assert board.archived_list()["assignee_ids"] == []


@pytest.mark.contract
def test_unassigned_user_is_not_listed_next_to_a_current_assignee_of_the_same_work_item(board):
    alice = add_member(board.project, "alice")
    bob = add_member(board.project, "bob")
    issue = board.new_issue("shared")
    for user in (alice, bob):
        IssueAssignee.objects.create(issue=issue, assignee=user, project=board.project, workspace=board.workspace)
    IssueAssignee.objects.filter(issue=issue, assignee=alice).delete()
    board.archive()

    assert board.archived_list()["assignee_ids"] == [bob.id]
