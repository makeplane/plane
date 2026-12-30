# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from ..base import BaseAPIView
from plane.db.models.workspace import WorkspaceUserPreference
from plane.app.serializers.workspace import WorkspaceUserPreferenceSerializer
from plane.app.permissions import allow_permission, ROLE
from plane.db.models import Workspace


# Third party imports
from rest_framework.response import Response
from rest_framework import status


# Items of the workspace section of the sidebar, ordered by the user.
WORKSPACE_KEYS = (
    WorkspaceUserPreference.UserPreferenceKeys.VIEWS,
    WorkspaceUserPreference.UserPreferenceKeys.ANALYTICS,
    WorkspaceUserPreference.UserPreferenceKeys.ARCHIVES,
)
# Items of the personal part of the sidebar, ordered by the user.
PERSONAL_KEYS = (
    WorkspaceUserPreference.UserPreferenceKeys.STICKIES,
    WorkspaceUserPreference.UserPreferenceKeys.YOUR_WORK,
    WorkspaceUserPreference.UserPreferenceKeys.DRAFTS,
)


class WorkspaceUserPreferenceViewSet(BaseAPIView):
    model = WorkspaceUserPreference
    use_read_replica = True

    def get_serializer_class(self):
        return WorkspaceUserPreferenceSerializer

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)

        get_preference = WorkspaceUserPreference.objects.filter(user=request.user, workspace_id=workspace.id)

        keys = [key for key, _ in WorkspaceUserPreference.UserPreferenceKeys.choices]
        existing = set(get_preference.values_list("key", flat=True))
        create_preference_keys = [key for key in keys if key not in existing]
        # shown from the start
        pinned = {
            WorkspaceUserPreference.UserPreferenceKeys.DRAFTS,
            WorkspaceUserPreference.UserPreferenceKeys.YOUR_WORK,
            WorkspaceUserPreference.UserPreferenceKeys.STICKIES,
            WorkspaceUserPreference.UserPreferenceKeys.HOME,
            WorkspaceUserPreference.UserPreferenceKeys.WORKSPACE_SECTION,
            WorkspaceUserPreference.UserPreferenceKeys.CURRENT_ACTIVITY,
            WorkspaceUserPreference.UserPreferenceKeys.WORK_ITEM_TEMPLATES,
        }

        if create_preference_keys:
            orders = {key: 65535 + (i * 10000) for i, key in enumerate(create_preference_keys)}
            activity = WorkspaceUserPreference.UserPreferenceKeys.CURRENT_ACTIVITY
            if activity in orders:
                # first among the personal items, right under the home item, until the user moves it
                personal = dict(get_preference.filter(key__in=PERSONAL_KEYS).values_list("key", "sort_order"))
                personal.update({key: order for key, order in orders.items() if key in PERSONAL_KEYS})
                orders[activity] = min(personal.values(), default=65535) - 1
            templates = WorkspaceUserPreference.UserPreferenceKeys.WORK_ITEM_TEMPLATES
            if templates in orders:
                # last in the workspace section until the user moves it
                section = dict(get_preference.filter(key__in=WORKSPACE_KEYS).values_list("key", "sort_order"))
                section.update({key: order for key, order in orders.items() if key in WORKSPACE_KEYS})
                orders[templates] = max(section.values(), default=65535) + 1
            WorkspaceUserPreference.objects.bulk_create(
                [
                    WorkspaceUserPreference(
                        key=key,
                        user=request.user,
                        workspace=workspace,
                        sort_order=orders[key],
                        is_pinned=key in pinned,
                    )
                    for key in create_preference_keys
                ],
                batch_size=10,
                ignore_conflicts=True,
            )

        preferences = (
            WorkspaceUserPreference.objects.filter(user=request.user, workspace_id=workspace.id)
            .order_by("sort_order")
            .values("key", "is_pinned", "sort_order")
        )

        user_preferences = {}

        for preference in preferences:
            user_preferences[(str(preference["key"]))] = {
                "is_pinned": preference["is_pinned"],
                "sort_order": preference["sort_order"],
            }
        return Response(
            user_preferences,
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def patch(self, request, slug):
        for data in request.data:
            key = data.pop("key", None)
            if not key:
                continue

            preference = WorkspaceUserPreference.objects.filter(
                key=key, workspace__slug=slug, user=request.user
            ).first()

            if not preference:
                continue

            if "is_pinned" in data:
                preference.is_pinned = data["is_pinned"]

            if "sort_order" in data:
                preference.sort_order = data["sort_order"]

            preference.save(update_fields=["is_pinned", "sort_order"])

        return Response({"message": "Successfully updated"}, status=status.HTTP_200_OK)
