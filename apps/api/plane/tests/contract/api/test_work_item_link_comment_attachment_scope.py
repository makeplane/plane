# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The work item link, comment, attachment and activity routes, per kind of work item.

In an archived project a link is neither created nor updated: both routes answer the 404 of the work item read, and
nothing is written.
"""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import (
    FileAsset,
    Intake,
    IntakeIssue,
    Issue,
    IssueActivity,
    IssueComment,
    IssueLink,
    Project,
    ProjectMember,
    State,
    WorkspaceMember,
)
from plane.tests.factories import UserFactory

MEMBER, GUEST = 15, 5
KINDS = ["regular", "triage", "draft", "archived", "archived_project"]

# name: (method, path under the work item, body, answer on a regular work item)
ROUTES = {
    "list links": ("get", "links/", None, 200),
    "retrieve link": ("get", "links/{link}/", None, 200),
    "list comments": ("get", "comments/", None, 200),
    "retrieve comment": ("get", "comments/{comment}/", None, 200),
    "list activities": ("get", "activities/", None, 200),
    "retrieve activity": ("get", "activities/{activity}/", None, 200),
    "list attachments": ("get", "attachments/", None, 200),
    "download attachment": ("get", "attachments/{uploaded}/", None, 302),
    "create link": ("post", "links/", {"url": "https://example.com/new"}, 201),
    "update link": ("patch", "links/{link}/", {"title": "Renamed"}, 200),
    "delete link": ("delete", "links/{link}/", None, 204),
    "create comment": ("post", "comments/", {"comment_html": "<p>New</p>"}, 201),
    "update comment": ("patch", "comments/{comment}/", {"comment_html": "<p>Edited</p>"}, 200),
    "delete comment": ("delete", "comments/{comment}/", None, 204),
    "create attachment": ("post", "attachments/", {"name": "a.png", "type": "image/png", "size": 100}, 200),
    "confirm attachment upload": ("patch", "attachments/{pending}/", {}, 204),
    "delete attachment": ("delete", "attachments/{uploaded}/", None, 204),
}
LINK_WRITES = {"create link", "update link", "delete link"}  # not open to guests
NOT_FOUND_IN_ARCHIVED_PROJECT = {"retrieve link", "retrieve comment", "retrieve activity", "create link", "update link"}


def _saved(instance, created_by):
    instance.save(created_by_id=created_by.id)
    return instance


def _work_item(workspace, caller, kind="regular", role=MEMBER):
    """A work item of the given kind created by someone else, with a link, an activity, and the caller's own comment
    and attachments."""
    project = Project.objects.create(
        name="Project", identifier="WI", workspace=workspace, intake_view=True, guest_view_all_features=True
    )
    WorkspaceMember.objects.update_or_create(workspace=workspace, member=caller, defaults={"role": role})
    ProjectMember.objects.create(project=project, member=caller, workspace=workspace, role=role, is_active=True)
    creator = UserFactory()
    group = {"triage": "triage", "archived": "completed"}.get(kind, "unstarted")
    state = State.objects.create(
        name=kind, color="#000000", group=group, is_triage=kind == "triage", project=project, workspace=workspace
    )
    issue = _saved(
        Issue(
            name="Original",
            project=project,
            workspace=workspace,
            state=state,
            is_draft=kind == "draft",
            archived_at=timezone.now().date() if kind == "archived" else None,
        ),
        creator,
    )
    if kind == "triage":
        intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
        IntakeIssue.objects.create(intake=intake, issue=issue, project=project, workspace=workspace)
    scope = {"issue": issue, "project": project, "workspace": workspace}
    attachment = {"size": 1, "entity_type": FileAsset.EntityTypeContext.ISSUE_ATTACHMENT, **scope}
    link = _saved(IssueLink(url="https://example.com/original", title="Original", **scope), creator)
    ids = {
        "link": link.id,
        "comment": _saved(IssueComment(comment_html="<p>Own</p>", actor=caller, **scope), caller).id,
        "activity": IssueActivity.objects.create(field="name", verb="updated", actor=creator, **scope).id,
        "uploaded": _saved(FileAsset(asset="key/uploaded.png", is_uploaded=True, **attachment), caller).id,
        "pending": _saved(FileAsset(asset="key/pending.png", **attachment), caller).id,
    }
    if kind == "archived_project":
        project.archived_at = timezone.now()
        project.save(update_fields=["archived_at"])
    url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/"
    return SimpleNamespace(issue=issue, link=link, ids=ids, url=url)


def _call(client, item, route):
    method, path, body, _ = ROUTES[route]
    return getattr(client, method)(item.url + path.format(**item.ids), body, format="json")


@pytest.fixture(autouse=True)
def storage():
    with mock.patch("plane.api.views.issue.S3Storage") as storage:
        storage.return_value.generate_presigned_post.return_value = {}
        storage.return_value.generate_presigned_url.return_value = "https://example.com/file"
        yield storage


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
class TestWorkItemLinkCommentAttachmentScope:
    @pytest.mark.parametrize("role", [MEMBER, GUEST])
    @pytest.mark.parametrize("kind", KINDS)
    def test_routes_per_kind_of_work_item(self, api_key_client, workspace, create_user, kind, role):
        item = _work_item(workspace, create_user, kind, role)
        routes = [route for route in ROUTES if role == MEMBER or route not in LINK_WRITES]

        answers = {route: _call(api_key_client, item, route).status_code for route in routes}

        assert answers == {
            route: 404 if kind == "archived_project" and route in NOT_FOUND_IN_ARCHIVED_PROJECT else ROUTES[route][3]
            for route in routes
        }

    @pytest.mark.parametrize("route", ["create link", "update link"])
    def test_link_is_not_written_in_an_archived_project(self, api_key_client, workspace, create_user, route):
        item = _work_item(workspace, create_user, "archived_project")

        response = _call(api_key_client, item, route)

        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
        assert response.data == api_key_client.get(item.url).data
        assert list(IssueLink.objects.filter(issue=item.issue).values_list("title", flat=True)) == ["Original"]

    def test_link_is_still_written_in_an_active_project(self, api_key_client, workspace, create_user):
        item = _work_item(workspace, create_user)

        created = _call(api_key_client, item, "create link")
        updated = _call(api_key_client, item, "update link")

        assert (created.status_code, updated.status_code) == (status.HTTP_201_CREATED, status.HTTP_200_OK)
        item.link.refresh_from_db()
        assert item.link.title == "Renamed"
        assert IssueLink.objects.filter(issue=item.issue).count() == 2
