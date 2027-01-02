# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work item relations only reach work items the caller can view.

Relations can cross projects, so the related side of a relation is checked with
``visible_issue_q``: active project membership, and for a GUEST on a project
without ``guest_view_all_features`` only the work items they created. This
covers creating relations (app and v1 API), the relation list, removing a
relation, and the ``issue_relation`` / ``issue_related`` expands on the work
item detail endpoints.
"""

import json
from unittest import mock
from uuid import uuid4

import pytest
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    Issue,
    IssueRelation,
    Project,
    ProjectMember,
    User,
    WorkspaceMember,
)

RELATION_TYPES = ["blocked_by", "duplicate", "relates_to", "start_before", "finish_before"]
RELATION_GROUPS = [
    "blocking",
    "blocked_by",
    "duplicate",
    "relates_to",
    "start_after",
    "start_before",
    "finish_after",
    "finish_before",
]


@pytest.fixture(autouse=True)
def _activity():
    """Stub the deferred activity task and base_host (needs APP_BASE_URL, unset in tests)."""
    with (
        mock.patch("plane.app.views.issue.relation.issue_activity") as app_activity,
        mock.patch("plane.app.views.issue.relation.base_host", return_value="http://testserver"),
        mock.patch("plane.api.views.issue.issue_activity"),
        mock.patch("plane.api.views.issue.base_host", return_value="http://testserver"),
        mock.patch("plane.app.views.issue.base.recent_visited_task"),
    ):
        yield app_activity


def _project(workspace, owner, identifier, **extra):
    project = Project.objects.create(
        name=identifier, identifier=identifier, workspace=workspace, created_by=owner, **extra
    )
    ProjectMember.objects.create(project=project, member=owner, workspace=workspace, role=20)
    return project


def _issue(name, project, author):
    # BaseModel.save overwrites created_by from the request user, so set it explicitly.
    issue = Issue(name=name, project=project, workspace=project.workspace)
    issue.save(created_by_id=author.id)
    return issue


def _relate(workspace, project, issue, related_issue, relation_type="relates_to"):
    return IssueRelation.objects.create(
        issue=issue, related_issue=related_issue, relation_type=relation_type, project=project, workspace=workspace
    )


@pytest.fixture
def member(db, workspace):
    """A workspace member who belongs to some projects of the workspace but not all."""
    unique_id = uuid4().hex[:8]
    user = User.objects.create(email=f"member-{unique_id}@plane.so", username=f"member_{unique_id}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def member_client(member):
    client = APIClient()
    client.force_authenticate(user=member)
    return client


@pytest.fixture
def home_project(workspace, create_user, member):
    project = _project(workspace, create_user, "HOME")
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=15)
    return project


@pytest.fixture
def other_project(workspace, create_user, member):
    """A second project the caller is a member of: relations into it stay allowed."""
    project = _project(workspace, create_user, "OTHER")
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=15)
    return project


@pytest.fixture
def secret_project(workspace, create_user):
    """A secret project in the same workspace the caller does not belong to."""
    return _project(workspace, create_user, "SECRET", network=0)


@pytest.fixture
def guest_project(workspace, create_user, member):
    """A project where the caller is a GUEST without guest_view_all_features."""
    project = _project(workspace, create_user, "GUEST")
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=5)
    return project


@pytest.fixture
def home_issue(home_project, member):
    return _issue("Home work item", home_project, member)


@pytest.fixture
def other_issue(other_project, create_user):
    return _issue("Other project work item", other_project, create_user)


@pytest.fixture
def secret_issue(secret_project, create_user):
    return _issue("Secret project work item", secret_project, create_user)


@pytest.fixture
def guest_foreign_issue(guest_project, create_user):
    """Created by another member, so hidden from the restricted guest."""
    return _issue("Guest project work item by someone else", guest_project, create_user)


@pytest.fixture
def guest_own_issue(guest_project, member):
    return _issue("Guest project work item by the caller", guest_project, member)


@pytest.fixture
def seeded(workspace, home_project, other_project, secret_project, guest_project, home_issue, create_user, member):
    """Relate ``home_issue`` to visible and hidden work items in every relation group.

    Returns ``(visible_ids, hidden_ids)``.
    """
    targets = [
        (other_project, create_user, True),
        (guest_project, member, True),
        (secret_project, create_user, False),
        (guest_project, create_user, False),
    ]
    visible, hidden = set(), set()
    for relation_type in RELATION_TYPES:
        for outgoing in (True, False):
            for project, author, is_visible in targets:
                target = _issue(f"{project.identifier} {relation_type} {outgoing}", project, author)
                if outgoing:
                    _relate(workspace, home_project, home_issue, target, relation_type)
                else:
                    _relate(workspace, home_project, target, home_issue, relation_type)
                (visible if is_visible else hidden).add(str(target.id))
    return visible, hidden


def relation_url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/issue-relation/"


def remove_relation_url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/remove-relation/"


def _related_rows(issue_id):
    return IssueRelation.objects.filter(Q(issue_id=issue_id) | Q(related_issue_id=issue_id))


def _requested_issue_ids(activity):
    assert activity.delay.called
    return {str(i) for i in json.loads(activity.delay.call_args.kwargs["requested_data"])["issues"]}


@pytest.mark.contract
@pytest.mark.django_db
class TestRelationCreateVisibility:
    @pytest.mark.parametrize("relation_type", ["unknown", "", ["blocked_by"]])
    def test_invalid_type_does_not_create_relation(
        self, _activity, member_client, workspace, home_project, home_issue, other_issue, relation_type
    ):
        payload = {"relation_type": relation_type, "issues": [str(other_issue.id)]}
        response = member_client.post(relation_url(workspace, home_project, home_issue), payload, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not IssueRelation.objects.filter(issue=home_issue, related_issue=other_issue).exists()

    @pytest.mark.parametrize("relation_type", ["blocked_by", "blocking"])
    def test_create_skips_work_items_the_caller_cannot_view(
        self,
        _activity,
        member_client,
        workspace,
        home_project,
        home_issue,
        other_issue,
        secret_issue,
        guest_foreign_issue,
        guest_own_issue,
        relation_type,
    ):
        payload = {
            "relation_type": relation_type,
            "issues": [str(secret_issue.id), str(guest_foreign_issue.id), str(other_issue.id), str(guest_own_issue.id)],
        }
        response = member_client.post(relation_url(workspace, home_project, home_issue), payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert {str(row["id"]) for row in response.data} == {str(other_issue.id), str(guest_own_issue.id)}
        assert secret_issue.name not in str(response.data)
        assert guest_foreign_issue.name not in str(response.data)
        assert not _related_rows(secret_issue.id).exists()
        assert not _related_rows(guest_foreign_issue.id).exists()
        assert _related_rows(other_issue.id).count() == 1
        assert _related_rows(guest_own_issue.id).count() == 1
        assert _requested_issue_ids(_activity) == {str(other_issue.id), str(guest_own_issue.id)}

    def test_create_with_only_hidden_work_items_writes_nothing(
        self, _activity, member_client, workspace, home_project, home_issue, secret_issue
    ):
        payload = {"relation_type": "relates_to", "issues": [str(secret_issue.id)]}
        response = member_client.post(relation_url(workspace, home_project, home_issue), payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert response.data == []
        assert not _related_rows(home_issue.id).exists()
        assert _requested_issue_ids(_activity) == set()

    def test_restricted_guest_cannot_create_relations(
        self, member_client, workspace, guest_project, guest_own_issue, guest_foreign_issue
    ):
        payload = {"relation_type": "relates_to", "issues": [str(guest_foreign_issue.id)]}
        response = member_client.post(relation_url(workspace, guest_project, guest_own_issue), payload, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not _related_rows(guest_foreign_issue.id).exists()

    def test_v1_create_skips_work_items_the_caller_cannot_view(
        self, workspace, home_project, home_issue, other_issue, secret_issue, guest_foreign_issue, member
    ):
        token = APIToken.objects.create(user=member, label="relations", token=f"plane_api_{uuid4().hex}")
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.token)
        payload = {
            "relation_type": "blocked_by",
            "issues": [str(secret_issue.id), str(guest_foreign_issue.id), str(other_issue.id)],
        }
        response = client.post(
            f"/api/v1/workspaces/{workspace.slug}/projects/{home_project.id}/work-items/{home_issue.id}/relations/",
            payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert {str(row["id"]) for row in response.data} == {str(other_issue.id)}
        assert not _related_rows(secret_issue.id).exists()
        assert not _related_rows(guest_foreign_issue.id).exists()


@pytest.mark.contract
@pytest.mark.django_db
class TestRelationListVisibility:
    def test_list_only_returns_visible_work_items_in_every_group(
        self, member_client, workspace, home_project, home_issue, seeded
    ):
        visible, hidden = seeded
        response = member_client.get(relation_url(workspace, home_project, home_issue))

        assert response.status_code == status.HTTP_200_OK
        listed = set()
        for group in RELATION_GROUPS:
            ids = {str(row["id"]) for row in response.data[group]}
            assert ids, f"{group} lost its visible relations"
            assert not ids & hidden, f"{group} returned work items the caller cannot view"
            listed |= ids
        assert listed == visible

    def test_project_admin_still_lists_every_relation(
        self, session_client, workspace, home_project, home_issue, seeded
    ):
        visible, hidden = seeded
        response = session_client.get(relation_url(workspace, home_project, home_issue))

        assert response.status_code == status.HTTP_200_OK
        listed = {str(row["id"]) for group in RELATION_GROUPS for row in response.data[group]}
        assert listed == visible | hidden

    def test_restricted_guest_only_lists_own_work_items(
        self, member_client, workspace, guest_project, guest_own_issue, guest_foreign_issue, member
    ):
        own_related = _issue("Another work item by the caller", guest_project, member)
        _relate(workspace, guest_project, guest_own_issue, own_related)
        _relate(workspace, guest_project, guest_own_issue, guest_foreign_issue, "duplicate")

        url = relation_url(workspace, guest_project, guest_own_issue)
        response = member_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert {str(row["id"]) for row in response.data["relates_to"]} == {str(own_related.id)}
        assert list(response.data["duplicate"]) == []

        guest_project.guest_view_all_features = True
        guest_project.save(update_fields=["guest_view_all_features"])
        response = member_client.get(url)
        assert {str(row["id"]) for row in response.data["duplicate"]} == {str(guest_foreign_issue.id)}


def _expand_ids(endpoint, client, workspace, project, issue):
    """Ids under the issue_relation and issue_related expands of ``issue``."""
    expand = {"expand": "issue_relation,issue_related"}
    if endpoint == "retrieve":
        response = client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/", expand)
        rows = [response.data]
    elif endpoint == "identifier":
        response = client.get(
            f"/api/workspaces/{workspace.slug}/work-items/{project.identifier}-{issue.sequence_id}/", expand
        )
        rows = [response.data]
    elif endpoint == "archived":
        Issue.objects.filter(pk=issue.pk).update(archived_at=timezone.now())
        response = client.get(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/archive/", expand
        )
        rows = [response.data]
    elif endpoint == "list":
        response = client.get(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/list/", {"issues": str(issue.id), **expand}
        )
        rows = response.data
    else:
        response = client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues-detail/", expand)
        rows = response.data["results"]
    assert response.status_code == status.HTTP_200_OK, response.data
    (row,) = [row for row in rows if str(row["id"]) == str(issue.id)]
    return {str(r["id"]) for r in row["issue_relation"]} | {str(r["id"]) for r in row["issue_related"]}


EXPAND_ENDPOINTS = ["retrieve", "identifier", "archived", "list", "detail"]


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("endpoint", EXPAND_ENDPOINTS)
class TestRelationExpandVisibility:
    def test_expand_only_returns_visible_work_items(
        self, endpoint, member_client, workspace, home_project, home_issue, seeded
    ):
        visible, _hidden = seeded
        assert _expand_ids(endpoint, member_client, workspace, home_project, home_issue) == visible

    def test_project_admin_still_expands_every_relation(
        self, endpoint, session_client, workspace, home_project, home_issue, seeded
    ):
        visible, hidden = seeded
        assert _expand_ids(endpoint, session_client, workspace, home_project, home_issue) == visible | hidden


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("endpoint", ["retrieve", "identifier", "list", "detail"])
def test_restricted_guest_expand_hides_other_members_work_items(
    endpoint, member_client, workspace, guest_project, guest_own_issue, guest_foreign_issue, member
):
    own_related = _issue("Another work item by the caller", guest_project, member)
    _relate(workspace, guest_project, guest_own_issue, own_related)
    _relate(workspace, guest_project, guest_foreign_issue, guest_own_issue, "blocked_by")

    assert _expand_ids(endpoint, member_client, workspace, guest_project, guest_own_issue) == {str(own_related.id)}


@pytest.mark.contract
@pytest.mark.django_db
class TestRelationRemoveVisibility:
    def test_remove_with_hidden_other_side_is_not_found(
        self, _activity, member_client, workspace, home_project, home_issue, secret_issue
    ):
        relation = _relate(workspace, home_project, home_issue, secret_issue)
        response = member_client.post(
            remove_relation_url(workspace, home_project, home_issue),
            {"related_issue": str(secret_issue.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        relation.refresh_from_db()
        assert relation.deleted_at is None
        assert not _activity.delay.called

    def test_remove_with_visible_other_side_still_works(
        self, member_client, workspace, home_project, home_issue, other_issue
    ):
        relation = _relate(workspace, home_project, other_issue, home_issue, "blocked_by")
        response = member_client.post(
            remove_relation_url(workspace, home_project, home_issue),
            {"related_issue": str(other_issue.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_204_NO_CONTENT
        relation.refresh_from_db()
        assert relation.deleted_at is not None


@pytest.mark.contract
@pytest.mark.django_db
def test_relation_picker_search_only_returns_visible_work_items(
    member_client, workspace, home_project, home_issue, other_issue, secret_issue, guest_foreign_issue, guest_own_issue
):
    """The relation picker's workspace-level search already applies the same rule."""
    response = member_client.get(
        f"/api/workspaces/{workspace.slug}/projects/{home_project.id}/search-issues/",
        {"workspace_search": "true", "issue_relation": "true", "issue_id": str(home_issue.id)},
    )

    assert response.status_code == status.HTTP_200_OK
    ids = {str(row["id"]) for row in response.data}
    assert {str(other_issue.id), str(guest_own_issue.id)} <= ids
    assert not ids & {str(secret_issue.id), str(guest_foreign_issue.id)}
