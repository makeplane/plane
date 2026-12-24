# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Soft-deleted module memberships on the public module endpoints.

PATCH /api/v1/workspaces/<slug>/projects/<project_id>/modules/<pk>/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/modules/<pk>/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/modules/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/modules-lite/

Replacing a module's members soft-deletes the old rows, and the response
used to keep listing them (and list a re-added user twice).
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from plane.db.models import Module, ModuleMember, Project, ProjectMember, User


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Module Members Project",
        identifier="MMP",
        workspace=workspace,
        created_by=create_user,
        module_view=True,
    )
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def module(db, project):
    return Module.objects.create(name="Members Module", project=project, workspace=project.workspace)


@pytest.fixture
def users(db, project):
    """Two more project members, A and B."""
    created = []
    for name in ("a", "b"):
        user = User.objects.create(
            email=f"module-member-{name}@plane.so", username=f"module-member-{name}", first_name=name
        )
        ProjectMember.objects.create(workspace=project.workspace, project=project, member=user, role=15, is_active=True)
        created.append(str(user.id))
    return created


def _base(module):
    return f"/api/v1/workspaces/{module.workspace.slug}/projects/{module.project_id}/modules/"


def _patch(client, module, members):
    response = client.patch(f"{_base(module)}{module.id}/", {"members": members}, format="json")
    assert response.status_code == status.HTTP_200_OK


def _detail_members(client, module):
    response = client.get(f"{_base(module)}{module.id}/")
    assert response.status_code == status.HTTP_200_OK
    return response.data["members"]


def _list_members(client, module, lite=False, expand=None):
    url = _base(module).replace("/modules/", "/modules-lite/") if lite else _base(module)
    response = client.get(url, {"expand": expand} if expand else None)
    assert response.status_code == status.HTTP_200_OK
    (item,) = [m for m in response.data["results"] if str(m["id"]) == str(module.id)]
    return item["members"]


@pytest.mark.contract
class TestModuleMembersSoftDeleted:
    @pytest.mark.django_db
    def test_replacing_members_drops_the_old_ones(self, api_key_client, module, users):
        user_a, user_b = users
        _patch(api_key_client, module, [user_a])
        assert _detail_members(api_key_client, module) == [user_a]

        _patch(api_key_client, module, [user_b])

        assert _detail_members(api_key_client, module) == [user_b]

    @pytest.mark.django_db
    def test_removing_then_readding_lists_the_member_once(self, api_key_client, module, users):
        user_a = users[0]
        _patch(api_key_client, module, [user_a])
        _patch(api_key_client, module, [])
        assert _detail_members(api_key_client, module) == []

        _patch(api_key_client, module, [user_a])

        assert _detail_members(api_key_client, module) == [user_a]

    @pytest.mark.django_db
    def test_list_endpoint_shows_the_corrected_members(self, api_key_client, module, users):
        user_a, user_b = users
        _patch(api_key_client, module, [user_a])
        _patch(api_key_client, module, [user_b])

        assert _list_members(api_key_client, module) == [user_b]

    @pytest.mark.django_db
    def test_lite_list_endpoint_shows_the_corrected_members(self, api_key_client, module, users):
        user_a, user_b = users
        _patch(api_key_client, module, [user_a])
        _patch(api_key_client, module, [user_b])

        assert [str(member) for member in _list_members(api_key_client, module, lite=True)] == [user_b]

    @pytest.mark.django_db
    def test_expanding_members_still_lists_ids_of_current_members(self, api_key_client, module, users):
        user_a, user_b = users
        _patch(api_key_client, module, [user_a])
        _patch(api_key_client, module, [user_b])

        assert _list_members(api_key_client, module, expand="members") == [user_b]

    @pytest.mark.django_db
    @pytest.mark.parametrize(("lite", "expand"), [(False, None), (True, None), (False, "members")])
    def test_listing_more_modules_does_not_add_queries(self, api_key_client, module, users, lite, expand):
        """Members come from one prefetch for the page, not a query per module."""

        def queries_to_list():
            with CaptureQueriesContext(connection) as captured:
                _list_members(api_key_client, module, lite=lite, expand=expand)
            return len(captured)

        _patch(api_key_client, module, users)
        with_one_module = queries_to_list()

        for name in ("Second", "Third"):
            other = Module.objects.create(name=name, project=module.project, workspace=module.workspace)
            for user_id in users:
                ModuleMember.objects.create(
                    module=other, member_id=user_id, project=module.project, workspace=module.workspace
                )

        assert queries_to_list() == with_one_module
