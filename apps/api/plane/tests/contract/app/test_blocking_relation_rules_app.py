# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which blocking relations are accepted, and the list of blocked work items."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.db.models import IssueRelation, Project, StateGroup, User

from .test_blocked_issue_state_transition_app import (  # noqa: F401 - fixtures
    _add_relation,
    _make_issue,
    _make_state,
    project,
)

BLOCKED_URL = "/api/workspaces/{slug}/blocked-work-items/"


@pytest.fixture
def items(db, project, workspace, create_user):  # noqa: F811
    return [_make_issue(name, project, workspace, create_user) for name in ("A", "B", "C")]


@pytest.fixture
def add(session_client, workspace, project):  # noqa: F811
    def _add(issue, relation_type, *others):
        return _add_relation(session_client, workspace, project, issue, relation_type, others)

    return _add


@pytest.mark.contract
@pytest.mark.django_db
class TestBlockingRelationRules:
    def test_an_item_cannot_block_itself(self, add, items):
        a, _, _ = items
        response = add(a, "blocked_by", a)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert not IssueRelation.objects.exists()

    def test_a_direct_loop_is_refused(self, add, items):
        a, b, _ = items
        assert add(a, "blocked_by", b).status_code == status.HTTP_201_CREATED

        response = add(b, "blocked_by", a)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "loop" in response.data["error"]
        assert IssueRelation.objects.count() == 1

    def test_a_longer_loop_is_refused_from_the_blocking_side_too(self, add, items):
        a, b, c = items
        add(a, "blocked_by", b)  # A waits for B
        add(b, "blocked_by", c)  # B waits for C

        response = add(a, "blocking", c)  # C would wait for A

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert IssueRelation.objects.count() == 2

    def test_one_bad_item_refuses_the_whole_request(self, add, items):
        a, b, c = items
        add(a, "blocked_by", b)

        response = add(b, "blocked_by", c, a)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert IssueRelation.objects.count() == 1

    def test_another_relation_between_the_two_is_reported_not_swallowed(self, add, items):
        a, b, _ = items
        add(a, "relates_to", b)

        response = add(a, "blocked_by", b)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data

    def test_adding_the_same_relation_again_changes_nothing(self, add, items):
        a, b, _ = items
        add(a, "blocked_by", b)

        assert add(a, "blocked_by", b).status_code == status.HTTP_201_CREATED
        assert IssueRelation.objects.count() == 1


@pytest.mark.contract
@pytest.mark.django_db
class TestBlockedWorkItemsList:
    def test_lists_both_sides_of_every_open_block(self, add, items, session_client, workspace, project):  # noqa: F811
        a, b, c = items
        add(a, "blocked_by", b, c)
        c.state = _make_state("Done", StateGroup.COMPLETED, project, workspace)
        c.save()

        response = session_client.get(BLOCKED_URL.format(slug=workspace.slug))

        def entry(issue):
            return {
                "id": str(issue.id),
                "name": issue.name,
                "sequence_id": issue.sequence_id,
                "project_id": str(project.id),
                "project_identifier": "BP",
            }

        assert response.status_code == status.HTTP_200_OK
        # c is finished, so it blocks nothing any more
        assert response.data == {
            str(a.id): {"blocked_by": [entry(b)], "blocking": []},
            str(b.id): {"blocked_by": [], "blocking": [entry(a)]},
        }

    def test_a_blocker_from_a_project_i_am_not_in_is_not_named(
        self,
        items,
        session_client,
        workspace,
        project,  # noqa: F811
        create_user,
    ):
        a = items[0]
        other = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, created_by=create_user)
        _make_state("Backlog", StateGroup.BACKLOG, other, workspace, is_default=True)
        secret = _make_issue("Secret work", other, workspace, create_user)
        IssueRelation.objects.create(
            issue=a, related_issue=secret, project=project, workspace=workspace, relation_type="blocked_by"
        )

        response = session_client.get(BLOCKED_URL.format(slug=workspace.slug))

        assert response.data[str(a.id)]["blocked_by"] == [{"id": None}]
        # nothing is keyed by a work item the user cannot open
        assert str(secret.id) not in response.data

    def test_items_of_projects_i_am_not_in_are_left_out(self, add, items, api_client, workspace):
        a, b, _ = items
        add(a, "blocked_by", b)
        stranger = User.objects.create(email="stranger@example.com", username="stranger")
        api_client.force_authenticate(user=stranger)

        response = api_client.get(BLOCKED_URL.format(slug=workspace.slug))

        assert response.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_200_OK)
        assert str(a.id) not in str(response.data)

    def test_empty_when_the_plan_does_not_include_blocking(self, add, items, session_client, workspace):
        a, b, _ = items
        add(a, "blocked_by", b)
        FeatureFlag.objects.create(code="task_blocking", name="Task blocking", is_active=True)

        response = session_client.get(BLOCKED_URL.format(slug=workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {}
