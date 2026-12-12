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
        response = session_client.patch(
            url, [{"key": self.KEY, "is_pinned": True, "sort_order": 999}], format="json"
        )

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
        response = session_client.patch(
            url, [{"key": self.KEY, "is_pinned": True, "sort_order": 42}], format="json"
        )

        assert response.status_code == status.HTTP_200_OK

        preference.refresh_from_db()
        assert preference.is_pinned is True
        assert preference.sort_order == 42


@pytest.mark.contract
class TestWorkspaceUserPreferenceDefaults:
    """Contract tests for the defaults created on the first GET of the sidebar preferences."""

    @pytest.mark.django_db
    def test_first_get_pins_workspace_sub_menus_by_default(self, session_client, create_user, workspace):
        """Views, Analytics and Archives are shown under the Workspace menu without opening "More"."""
        url = reverse("workspace-user-preference", kwargs={"slug": workspace.slug})
        response = session_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        pinned_by_default = {
            WorkspaceUserPreference.UserPreferenceKeys.VIEWS.value,
            WorkspaceUserPreference.UserPreferenceKeys.ANALYTICS.value,
            WorkspaceUserPreference.UserPreferenceKeys.ARCHIVES.value,
            WorkspaceUserPreference.UserPreferenceKeys.DRAFTS.value,
            WorkspaceUserPreference.UserPreferenceKeys.YOUR_WORK.value,
            WorkspaceUserPreference.UserPreferenceKeys.STICKIES.value,
        }
        for key in pinned_by_default:
            assert response.data[key]["is_pinned"] is True, key

        # Keys that are not in the Workspace menu stay unpinned.
        assert response.data[WorkspaceUserPreference.UserPreferenceKeys.ACTIVE_CYCLES.value]["is_pinned"] is False


@pytest.mark.contract
class TestPinWorkspaceSubmenusMigration:
    """The data migration pins Views, Analytics and Archives on rows that already exist."""

    @pytest.mark.django_db
    def test_migration_pins_existing_unpinned_submenus_only(self, create_user, workspace):
        import importlib

        from django.apps import apps as django_apps

        migration = importlib.import_module("plane.db.migrations.0143_pin_workspace_submenus")

        keys = WorkspaceUserPreference.UserPreferenceKeys
        WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key=keys.VIEWS.value, is_pinned=False, sort_order=1
        )
        WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key=keys.ARCHIVES.value, is_pinned=False, sort_order=2
        )
        WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key=keys.ANALYTICS.value, is_pinned=True, sort_order=3
        )
        WorkspaceUserPreference.objects.create(
            workspace=workspace, user=create_user, key=keys.ACTIVE_CYCLES.value, is_pinned=False, sort_order=4
        )

        migration.pin_workspace_submenus(django_apps, None)

        pinned = dict(
            WorkspaceUserPreference.objects.filter(user=create_user).values_list("key", "is_pinned")
        )
        assert pinned[keys.VIEWS.value] is True
        assert pinned[keys.ARCHIVES.value] is True
        assert pinned[keys.ANALYTICS.value] is True
        # Keys outside the Workspace menu are left alone.
        assert pinned[keys.ACTIVE_CYCLES.value] is False
