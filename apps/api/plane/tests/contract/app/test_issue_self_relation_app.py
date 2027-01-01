# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""App work item relation create rejects self-relations with 400 and writes nothing."""

from unittest import mock
from uuid import uuid4

import pytest
from django.db.models import Q
from rest_framework import status

from plane.db.models import Issue, IssueRelation, Project, ProjectMember, User, WorkspaceMember

RELATION_TYPES = [
    "blocked_by",
    "blocking",
    "duplicate",
    "relates_to",
    "start_before",
    "start_after",
    "finish_before",
    "finish_after",
]


@pytest.fixture(autouse=True)
def _no_side_effects(db):
    with (
        mock.patch("plane.app.views.issue.relation.issue_activity") as activity,
        mock.patch("plane.app.views.issue.relation.base_host", return_value="http://testserver"),
    ):
        yield activity


def _project(workspace, owner, identifier):
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace, created_by=owner)
    ProjectMember.objects.create(project=project, member=owner, workspace=workspace, role=20)
    return project


@pytest.fixture
def own_project(workspace, create_user):
    return _project(workspace, create_user, "SELF")


@pytest.fixture
def own_issue(own_project):
    return Issue.objects.create(name="Own", project=own_project, workspace=own_project.workspace)


@pytest.fixture
def other_issue(own_project):
    return Issue.objects.create(name="Other", project=own_project, workspace=own_project.workspace)


@pytest.fixture
def sibling_issue(workspace):
    colleague = User.objects.create(email=f"c-{uuid4().hex[:8]}@plane.so", username=uuid4().hex[:8])
    WorkspaceMember.objects.create(workspace=workspace, member=colleague, role=20)
    project = _project(workspace, colleague, "SIB")
    return Issue.objects.create(name="Sibling", project=project, workspace=workspace)


def _post(client, workspace, project, issue, relation_type, related_ids):
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/issue-relation/"
    return client.post(url, {"relation_type": relation_type, "issues": related_ids}, format="json")


def _relation_count(issue):
    return IssueRelation.objects.filter(Q(issue=issue) | Q(related_issue=issue)).count()


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("relation_type", RELATION_TYPES)
def test_self_relation_is_rejected(
    _no_side_effects, session_client, workspace, own_project, own_issue, relation_type
):
    response = _post(session_client, workspace, own_project, own_issue, relation_type, [str(own_issue.id)])

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert _relation_count(own_issue) == 0
    assert not _no_side_effects.delay.called


@pytest.mark.contract
@pytest.mark.django_db
def test_mixed_payload_with_self_is_rejected_atomically(
    _no_side_effects, session_client, workspace, own_project, own_issue, other_issue
):
    response = _post(
        session_client, workspace, own_project, own_issue, "blocked_by", [str(other_issue.id), str(own_issue.id)]
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert _relation_count(own_issue) == 0
    assert _relation_count(other_issue) == 0
    assert not _no_side_effects.delay.called


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("variant", ["upper", "hex"])
def test_self_relation_uuid_variants_are_rejected(
    _no_side_effects, session_client, workspace, own_project, own_issue, variant
):
    raw_id = str(own_issue.id).upper() if variant == "upper" else own_issue.id.hex
    response = _post(session_client, workspace, own_project, own_issue, "relates_to", [raw_id])

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert _relation_count(own_issue) == 0
    assert not _no_side_effects.delay.called


@pytest.mark.contract
@pytest.mark.django_db
def test_relation_with_other_issue_still_succeeds(
    _no_side_effects, session_client, workspace, own_project, own_issue, other_issue
):
    response = _post(session_client, workspace, own_project, own_issue, "blocked_by", [str(other_issue.id)])

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert _relation_count(own_issue) == 1
    assert _no_side_effects.delay.called


@pytest.mark.contract
@pytest.mark.django_db
def test_cross_project_url_issue_stays_404(
    _no_side_effects, session_client, workspace, own_project, sibling_issue
):
    response = _post(session_client, workspace, own_project, sibling_issue, "blocked_by", [str(sibling_issue.id)])

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
    assert _relation_count(sibling_issue) == 0
    assert not _no_side_effects.delay.called
