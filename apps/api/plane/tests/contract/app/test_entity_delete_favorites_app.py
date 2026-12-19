# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deleting a cycle or module removes every member's favorite of it.

The app's cycle and module delete only removed the requester's own favorite, so
another member who had favorited the cycle or module kept a favorite pointing at
nothing. The favorites list then returned it with no entity data. Archiving a
cycle or module, and deleting a page or view, already remove everyone's favorites.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Cycle, Module, UserFavorite, WorkspaceMember
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory


@pytest.fixture
def project(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="FAV")
    ProjectMemberFactory(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def member(db, workspace, project):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMemberFactory(project=project, member=user, role=15)
    return user


def _entity(entity_type, project, owner, name):
    if entity_type == "cycle":
        return Cycle.objects.create(name=name, project=project, workspace=project.workspace, owned_by=owner)
    return Module.objects.create(name=name, project=project, workspace=project.workspace)


def _favorite(user, entity_type, entity):
    return UserFavorite.objects.create(
        user=user,
        workspace=entity.workspace,
        project=entity.project,
        entity_type=entity_type,
        entity_identifier=entity.id,
    )


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("entity_type", ["cycle", "module"])
def test_delete_removes_every_members_favorite(
    session_client, workspace, project, create_user, member, mock_celery, entity_type
):
    entity = _entity(entity_type, project, create_user, "Doomed")
    kept = _entity(entity_type, project, create_user, "Kept")
    _favorite(create_user, entity_type, entity)
    _favorite(member, entity_type, entity)
    kept_favorite = _favorite(member, entity_type, kept)

    response = session_client.delete(
        f"/api/workspaces/{workspace.slug}/projects/{project.id}/{entity_type}s/{entity.id}/"
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not UserFavorite.objects.filter(entity_type=entity_type, entity_identifier=entity.id).exists()
    # Favorites of other cycles or modules stay
    assert UserFavorite.objects.filter(pk=kept_favorite.pk).exists()

    member_client = APIClient()
    member_client.force_authenticate(user=member)
    favorites = member_client.get(f"/api/workspaces/{workspace.slug}/user-favorites/")
    assert favorites.status_code == status.HTTP_200_OK
    assert [str(f["entity_identifier"]) for f in favorites.data] == [str(kept.id)]
