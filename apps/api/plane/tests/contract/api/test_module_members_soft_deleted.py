# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who a module lists as its members on the public module endpoints.

PATCH /api/v1/workspaces/<slug>/projects/<project_id>/modules/<pk>/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/modules/<pk>/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/modules/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/modules-lite/
GET   /api/v1/workspaces/<slug>/projects/<project_id>/archived-modules/

Replacing a module's members soft-deletes the old rows, and the response
used to keep listing them (and list a re-added user twice). Removing someone
from the workspace or the project leaves their module membership rows alone,
so those have to be left out when reading too.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status

from plane.db.models import Module, ModuleMember, Project, ProjectMember, User, WorkspaceMember

DETAIL = "detail"
LIST = "modules"
LITE_LIST = "modules-lite"
ARCHIVED_LIST = "archived-modules"
READS = [DETAIL, LIST, LITE_LIST, ARCHIVED_LIST]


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
    """Two more people in the workspace and the project, A and B."""
    created = []
    for name in ("a", "b"):
        user = User.objects.create(
            email=f"module-member-{name}@plane.so", username=f"module-member-{name}", first_name=name
        )
        WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=15)
        ProjectMember.objects.create(workspace=project.workspace, project=project, member=user, role=15, is_active=True)
        created.append(str(user.id))
    return created


def _base(module):
    return f"/api/v1/workspaces/{module.workspace.slug}/projects/{module.project_id}/modules/"


def _patch(client, module, members):
    response = client.patch(f"{_base(module)}{module.id}/", {"members": members}, format="json")
    assert response.status_code == status.HTTP_200_OK


def _archive(*modules):
    """Archived modules cannot be edited, so set their members before calling this."""
    Module.objects.filter(pk__in=[module.pk for module in modules]).update(archived_at=timezone.now())


def _detail_members(client, module):
    response = client.get(f"{_base(module)}{module.id}/")
    assert response.status_code == status.HTTP_200_OK
    return response.data["members"]


def _list_members(client, module, endpoint=LIST, expand=None):
    url = _base(module).replace("/modules/", f"/{endpoint}/")
    response = client.get(url, {"expand": expand} if expand else None)
    assert response.status_code == status.HTTP_200_OK
    (item,) = [m for m in response.data["results"] if str(m["id"]) == str(module.id)]
    return [str(member) for member in item["members"]]


def _read_members(client, module, read):
    if read == DETAIL:
        return _detail_members(client, module)
    return _list_members(client, module, endpoint=read)


@pytest.mark.contract
@pytest.mark.usefixtures("mock_celery")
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
    @pytest.mark.parametrize("endpoint", [LIST, LITE_LIST, ARCHIVED_LIST])
    def test_list_endpoints_show_the_corrected_members(self, api_key_client, module, users, endpoint):
        user_a, user_b = users
        _patch(api_key_client, module, [user_a])
        _patch(api_key_client, module, [user_b])
        if endpoint == ARCHIVED_LIST:
            _archive(module)

        assert _list_members(api_key_client, module, endpoint=endpoint) == [user_b]

    @pytest.mark.django_db
    def test_expanding_members_still_lists_ids_of_current_members(self, api_key_client, module, users):
        user_a, user_b = users
        _patch(api_key_client, module, [user_a])
        _patch(api_key_client, module, [user_b])

        assert _list_members(api_key_client, module, expand="members") == [user_b]

    @pytest.mark.django_db
    @pytest.mark.parametrize("read", READS)
    @pytest.mark.parametrize("membership", [WorkspaceMember, ProjectMember])
    def test_someone_no_longer_active_is_left_out(self, api_key_client, module, users, read, membership):
        """Leaving a workspace or a project clears ``is_active`` there and nothing else."""
        user_a, user_b = users
        _patch(api_key_client, module, users)
        if read == ARCHIVED_LIST:
            _archive(module)

        membership.objects.filter(member_id=user_a).update(is_active=False)

        assert _read_members(api_key_client, module, read) == [user_b]

    @pytest.mark.django_db
    def test_create_response_leaves_out_someone_no_longer_active(self, api_key_client, module, users):
        """Nothing is prefetched for the module a create returns."""
        user_a, user_b = users
        WorkspaceMember.objects.filter(member_id=user_a).update(is_active=False)

        response = api_key_client.post(_base(module), {"name": "Created Module", "members": users}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["members"] == [user_b]

    @pytest.mark.django_db
    def test_someone_inactive_in_the_project_cannot_be_added(self, api_key_client, module, users):
        user_a, user_b = users
        ProjectMember.objects.filter(member_id=user_a).update(is_active=False)

        _patch(api_key_client, module, users)

        # Read the rows: the responses leave an inactive person out either way.
        added = ModuleMember.objects.filter(module=module).values_list("member_id", flat=True)
        assert [str(member_id) for member_id in added] == [user_b]

    @pytest.mark.django_db
    @pytest.mark.parametrize("read", READS)
    def test_members_are_read_in_one_query(self, api_key_client, module, users, read):
        """Prefetching ``members`` as well would read the membership table a second time."""
        _patch(api_key_client, module, users)
        if read == ARCHIVED_LIST:
            _archive(module)

        with CaptureQueriesContext(connection) as captured:
            members = _read_members(api_key_client, module, read)

        assert sorted(members) == sorted(users)
        assert len([query for query in captured if '"module_members"' in query["sql"]]) == 1

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("endpoint", "expand"), [(LIST, None), (LITE_LIST, None), (ARCHIVED_LIST, None), (LIST, "members")]
    )
    def test_listing_more_modules_does_not_add_queries(self, api_key_client, module, users, endpoint, expand):
        """Members come from one prefetch for the page, not a query per module."""

        def queries_to_list():
            with CaptureQueriesContext(connection) as captured:
                _list_members(api_key_client, module, endpoint=endpoint, expand=expand)
            return len(captured)

        _patch(api_key_client, module, users)
        if endpoint == ARCHIVED_LIST:
            _archive(module)
        with_one_module = queries_to_list()

        others = [
            Module.objects.create(name=name, project=module.project, workspace=module.workspace)
            for name in ("Second", "Third")
        ]
        for other in others:
            for user_id in users:
                ModuleMember.objects.create(
                    module=other, member_id=user_id, project=module.project, workspace=module.workspace
                )
        if endpoint == ARCHIVED_LIST:
            _archive(*others)

        assert queries_to_list() == with_one_module
