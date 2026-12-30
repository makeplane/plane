# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from plane.db.models import User, WorkspaceMember
from plane.db.models.workspace import WorkspaceUserPreference


@pytest.mark.contract
class TestWorkspaceUserPreferencePatch:
    """Contract tests for the sidebar preference PATCH endpoint.

    Regression coverage for #9260: ``patch`` filtered ``WorkspaceUserPreference``
    by ``key``/``workspace__slug`` only, so in a workspace with multiple members
    ``.first()`` (ordered by ``-created_at``) could return — and mutate — another
    member's preference row instead of the requesting user's.
    """

    KEY = WorkspaceUserPreference.UserPreferenceKeys.ANALYTICS.value

    @pytest.mark.django_db
    def test_patch_only_updates_requesting_users_preference(self, session_client, create_user, workspace):
        """A member's PATCH must update only their own preference, never another member's."""
        # A second, more-recently-active member of the same workspace.
        other_user = User.objects.create(
            email="other@plane.so", username="other_user", first_name="Other", last_name="User"
        )
        WorkspaceMember.objects.create(workspace=workspace, member=other_user, role=15)

        own_pref = WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key=self.KEY, is_pinned=False, sort_order=100
        )
        other_pref = WorkspaceUserPreference.objects.create(
            workspace=workspace, user=other_user, key=self.KEY, is_pinned=False, sort_order=200
        )

        # Force the other member's row to sort first under the model's ``-created_at``
        # ordering, so an unscoped ``.first()`` would deterministically pick it.
        now = timezone.now()
        WorkspaceUserPreference.objects.filter(pk=own_pref.pk).update(created_at=now)
        WorkspaceUserPreference.objects.filter(pk=other_pref.pk).update(created_at=now + timedelta(minutes=1))

        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        response = session_client.patch(url, [{"key": self.KEY, "is_pinned": True, "sort_order": 999}], format="json")

        assert response.status_code == status.HTTP_200_OK

        own_pref.refresh_from_db()
        other_pref.refresh_from_db()

        # The requesting user's preference is updated...
        assert own_pref.is_pinned is True
        assert own_pref.sort_order == 999
        # ...and the other member's preference is left untouched.
        assert other_pref.is_pinned is False
        assert other_pref.sort_order == 200

    @pytest.mark.django_db
    def test_patch_updates_own_preference(self, session_client, create_user, workspace):
        """Baseline: a member's PATCH persists changes to their own preference row."""
        preference = WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key=self.KEY, is_pinned=False, sort_order=100
        )

        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        response = session_client.patch(url, [{"key": self.KEY, "is_pinned": True, "sort_order": 42}], format="json")

        assert response.status_code == status.HTTP_200_OK

        preference.refresh_from_db()
        assert preference.is_pinned is True
        assert preference.sort_order == 42


@pytest.mark.contract
class TestSidebarSections:
    """The home item and the workspace section start shown, and each user turns them off for themselves."""

    @pytest.mark.django_db
    def test_new_user_gets_home_and_workspace_section_shown(self, session_client, workspace):
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        response = session_client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["home"]["is_pinned"] is True
        assert response.data["workspace_section"]["is_pinned"] is True
        # the items inside the section keep their own defaults
        assert response.data["analytics"]["is_pinned"] is False
        assert response.data["drafts"]["is_pinned"] is True

    @pytest.mark.django_db
    def test_turning_off_and_on_is_kept(self, session_client, workspace):
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        session_client.get(url)
        session_client.patch(
            url,
            [{"key": "home", "is_pinned": False}, {"key": "workspace_section", "is_pinned": False}],
            format="json",
        )
        data = session_client.get(url).data
        assert data["home"]["is_pinned"] is False
        assert data["workspace_section"]["is_pinned"] is False
        session_client.patch(url, [{"key": "workspace_section", "is_pinned": True}], format="json")
        assert session_client.get(url).data["workspace_section"]["is_pinned"] is True

    @pytest.mark.django_db
    def test_each_key_is_created_once(self, session_client, create_user, workspace):
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        session_client.get(url)
        session_client.get(url)
        rows = WorkspaceUserPreference.objects.filter(user=create_user, workspace=workspace)
        keys = list(rows.values_list("key", flat=True))
        assert len(keys) == len(set(keys)) == len(WorkspaceUserPreference.UserPreferenceKeys.choices)


@pytest.mark.contract
class TestCurrentActivityItem:
    """The "Current activity" item starts shown, first among the personal items, and is the user's to move."""

    @pytest.mark.django_db
    def test_new_user_gets_it_shown_first(self, session_client, workspace):
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        data = session_client.get(url).data
        assert data["current_activity"]["is_pinned"] is True
        first = data["current_activity"]["sort_order"]
        assert all(first < data[key]["sort_order"] for key in ("your_work", "drafts", "stickies"))

    @pytest.mark.django_db
    def test_existing_user_gets_it_above_their_order(self, session_client, create_user, workspace):
        for key, order in (("your_work", 10), ("drafts", 20), ("stickies", 30)):
            WorkspaceUserPreference.objects.create(
                workspace=workspace, user=create_user, key=key, is_pinned=True, sort_order=order
            )
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        data = session_client.get(url).data
        assert data["current_activity"]["is_pinned"] is True
        assert data["current_activity"]["sort_order"] < 10
        # the other personal items keep their order
        assert data["your_work"]["sort_order"] == 10

    @pytest.mark.django_db
    def test_turned_off_and_moved(self, session_client, workspace):
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        session_client.get(url)
        session_client.patch(
            url, [{"key": "current_activity", "is_pinned": False, "sort_order": 999999}], format="json"
        )
        data = session_client.get(url).data
        assert data["current_activity"] == {"is_pinned": False, "sort_order": 999999}


@pytest.mark.contract
class TestWorkItemTemplatesItem:
    """The "Templates" item starts pinned, last in the workspace section."""

    @pytest.mark.django_db
    def test_new_user_gets_it_pinned_last(self, session_client, workspace):
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        data = session_client.get(url).data
        assert data["work_item_templates"]["is_pinned"] is True
        last = data["work_item_templates"]["sort_order"]
        assert all(last > data[key]["sort_order"] for key in ("views", "analytics", "archives"))

    @pytest.mark.django_db
    def test_existing_user_gets_it_below_their_order(self, session_client, create_user, workspace):
        for key, order in (("views", 200000), ("analytics", 1), ("archives", 2)):
            WorkspaceUserPreference.objects.create(
                workspace=workspace, user=create_user, key=key, is_pinned=True, sort_order=order
            )
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        data = session_client.get(url).data
        assert data["work_item_templates"]["is_pinned"] is True
        assert data["work_item_templates"]["sort_order"] > 200000
        assert data["analytics"]["sort_order"] == 1
