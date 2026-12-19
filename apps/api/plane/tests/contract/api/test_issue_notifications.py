# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from unittest.mock import patch

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State, User


@pytest.fixture
def project(db, workspace, create_user):
    """Create a test project with the user as an admin member and a default state."""
    project = Project.objects.create(
        name="Test Project",
        identifier="TP",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(
        project=project,
        member=create_user,
        role=20,  # Admin role
        is_active=True,
    )
    # A default state is required to create work items through the API
    State.objects.create(
        name="Backlog",
        color="#000000",
        group="backlog",
        default=True,
        project=project,
        workspace=workspace,
        created_by=create_user,
    )
    return project


@pytest.fixture
def create_issue(db, project, workspace, create_user):
    """Create an existing work item to update/assign in tests."""
    return Issue.objects.create(
        name="Existing Issue",
        project=project,
        workspace=workspace,
        created_by=create_user,
    )


@pytest.fixture
def assignee_user(db):
    """Create a second user that can be assigned to a work item."""
    user = User.objects.create(
        email="assignee@plane.so",
        username="assignee-user",
        first_name="Assignee",
        last_name="User",
    )
    user.set_password("assignee-password")
    user.save()
    return user


@pytest.mark.contract
class TestIssueNotificationContract:
    """
    Contract: creating and updating/assigning a work item through the external
    REST API (``/api/v1/...``) must trigger notifications, i.e. ``issue_activity``
    is dispatched with ``notification=True`` so subscribers and assignees are
    notified the same way the web app does. See makeplane/plane#9306.
    """

    def get_list_url(self, workspace_slug, project_id):
        """Helper to build the work item list/create endpoint URL."""
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/"

    def get_detail_url(self, workspace_slug, project_id, issue_id):
        """Helper to build the work item detail endpoint URL."""
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/"

    @pytest.mark.django_db
    def test_create_issue_triggers_notification(self, api_key_client, workspace, project):
        """Creating a work item via the external API dispatches a notifying activity."""
        url = self.get_list_url(workspace.slug, project.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.post(url, {"name": "New Issue"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert Issue.objects.filter(name="New Issue").exists()

        mock_issue_activity.delay.assert_called_once()
        kwargs = mock_issue_activity.delay.call_args.kwargs
        assert kwargs["type"] == "issue.activity.created"
        assert kwargs["notification"] is True

    @pytest.mark.django_db
    def test_update_issue_triggers_notification(self, api_key_client, workspace, project, create_issue):
        """Updating a work item via the external API dispatches a notifying activity."""
        url = self.get_detail_url(workspace.slug, project.id, create_issue.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.patch(url, {"name": "Renamed Issue"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        create_issue.refresh_from_db()
        assert create_issue.name == "Renamed Issue"

        mock_issue_activity.delay.assert_called_once()
        kwargs = mock_issue_activity.delay.call_args.kwargs
        assert kwargs["type"] == "issue.activity.updated"
        assert kwargs["notification"] is True

    @pytest.mark.django_db
    def test_assign_issue_triggers_notification(self, api_key_client, workspace, project, create_issue, assignee_user):
        """Assigning a work item via the external API dispatches a notifying activity."""
        ProjectMember.objects.create(
            project=project,
            member=assignee_user,
            role=15,  # Member role
            is_active=True,
        )
        url = self.get_detail_url(workspace.slug, project.id, create_issue.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.patch(url, {"assignees": [str(assignee_user.id)]}, format="json")

        assert response.status_code == status.HTTP_200_OK

        mock_issue_activity.delay.assert_called_once()
        kwargs = mock_issue_activity.delay.call_args.kwargs
        assert kwargs["type"] == "issue.activity.updated"
        assert kwargs["notification"] is True


@pytest.fixture
def create_comment(db, project, workspace, create_user, create_issue):
    """Create an existing comment to update/delete in tests."""
    from plane.db.models import IssueComment

    return IssueComment.objects.create(
        comment_html="<p>Existing comment</p>",
        issue=create_issue,
        project=project,
        workspace=workspace,
        actor=create_user,
        created_by=create_user,
    )


@pytest.fixture
def create_link(db, project, workspace, create_user, create_issue):
    """Create an existing link to update/delete in tests."""
    from plane.db.models import IssueLink

    return IssueLink.objects.create(
        url="https://example.com/existing",
        issue=create_issue,
        project=project,
        workspace=workspace,
        created_by=create_user,
    )


@pytest.mark.contract
class TestCommentLinkDeleteNotificationContract:
    """
    Contract: comment create/update/delete, link create/update/delete, and work
    item delete through the external REST API (``/api/v1/...``) must trigger
    notifications, i.e. ``issue_activity`` is dispatched with ``notification=True``
    the same way the web app views do. Complements makeplane/plane#9306 (which
    covered issue create/update) and covers makeplane/plane#7846.
    """

    def get_issue_url(self, workspace_slug, project_id, issue_id):
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/"

    def get_comments_url(self, workspace_slug, project_id, issue_id, pk=None):
        base = f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/comments/"
        return f"{base}{pk}/" if pk else base

    def get_links_url(self, workspace_slug, project_id, issue_id, pk=None):
        base = f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/links/"
        return f"{base}{pk}/" if pk else base

    def assert_notifying_activity(self, mock_issue_activity, activity_type):
        mock_issue_activity.delay.assert_called_once()
        kwargs = mock_issue_activity.delay.call_args.kwargs
        assert kwargs["type"] == activity_type
        assert kwargs["notification"] is True

    @pytest.mark.django_db
    def test_create_comment_triggers_notification(self, api_key_client, workspace, project, create_issue):
        """Creating a comment via the external API dispatches a notifying activity."""
        url = self.get_comments_url(workspace.slug, project.id, create_issue.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.post(url, {"comment_html": "<p>New comment</p>"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        self.assert_notifying_activity(mock_issue_activity, "comment.activity.created")

    @pytest.mark.django_db
    def test_create_comment_activity_carries_comment_id(self, api_key_client, workspace, project, create_issue):
        """The activity payload carries the created comment's id.

        ``create_comment_activity`` reads the comment id from ``requested_data``;
        without it the activity is not linked to the comment and members
        mentioned in the comment get no "mentioned" notification.
        """
        url = self.get_comments_url(workspace.slug, project.id, create_issue.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.post(url, {"comment_html": "<p>New comment</p>"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        mock_issue_activity.delay.assert_called_once()
        requested_data = json.loads(mock_issue_activity.delay.call_args.kwargs["requested_data"])
        assert requested_data["id"] == str(response.data["id"])

    @pytest.mark.django_db
    def test_update_comment_triggers_notification(
        self, api_key_client, workspace, project, create_issue, create_comment
    ):
        """Updating a comment via the external API dispatches a notifying activity."""
        url = self.get_comments_url(workspace.slug, project.id, create_issue.id, create_comment.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.patch(url, {"comment_html": "<p>Edited comment</p>"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        self.assert_notifying_activity(mock_issue_activity, "comment.activity.updated")

    @pytest.mark.django_db
    def test_delete_comment_triggers_notification(
        self, api_key_client, workspace, project, create_issue, create_comment
    ):
        """Deleting a comment via the external API dispatches a notifying activity."""
        url = self.get_comments_url(workspace.slug, project.id, create_issue.id, create_comment.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        self.assert_notifying_activity(mock_issue_activity, "comment.activity.deleted")

    @pytest.mark.django_db
    def test_create_link_triggers_notification(self, api_key_client, workspace, project, create_issue):
        """Creating a link via the external API dispatches a notifying activity."""
        url = self.get_links_url(workspace.slug, project.id, create_issue.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.post(url, {"url": "https://example.com/new"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        self.assert_notifying_activity(mock_issue_activity, "link.activity.created")

    @pytest.mark.django_db
    def test_update_link_triggers_notification(self, api_key_client, workspace, project, create_issue, create_link):
        """Updating a link via the external API dispatches a notifying activity."""
        url = self.get_links_url(workspace.slug, project.id, create_issue.id, create_link.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.patch(url, {"url": "https://example.com/edited"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        self.assert_notifying_activity(mock_issue_activity, "link.activity.updated")

    @pytest.mark.django_db
    def test_delete_link_triggers_notification(self, api_key_client, workspace, project, create_issue, create_link):
        """Deleting a link via the external API dispatches a notifying activity."""
        url = self.get_links_url(workspace.slug, project.id, create_issue.id, create_link.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        self.assert_notifying_activity(mock_issue_activity, "link.activity.deleted")

    @pytest.mark.django_db
    def test_delete_issue_triggers_notification(self, api_key_client, workspace, project, create_issue):
        """Deleting a work item via the external API dispatches a notifying activity."""
        url = self.get_issue_url(workspace.slug, project.id, create_issue.id)

        with patch("plane.api.views.issue.issue_activity") as mock_issue_activity:
            response = api_key_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        self.assert_notifying_activity(mock_issue_activity, "issue.activity.deleted")
