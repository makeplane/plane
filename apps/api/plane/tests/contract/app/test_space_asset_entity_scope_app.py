# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Imported pytest fixtures are requested by parameter name, which F811 misreads as redefinition.
# ruff: noqa: F811

"""The public Space asset handlers only change a user's own comment images: not the project's
issue attachments or description images they uploaded as a member, nor images of a comment that
is not their own EXTERNAL comment on the board."""

import pytest
from rest_framework import status

from plane.db.models import FileAsset, Issue, IssueComment, State
from plane.tests.contract.app.test_space_asset_mutation_scope_app import (  # noqa: F401
    BULK_URL,
    DELETE_URL,
    RESTORE_URL,
    _asset,
    _client,
    board,
    owner,
    project,
)


@pytest.fixture
def internal_comment(workspace, project, owner):
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)
    issue = Issue.objects.create(name="Issue", workspace=workspace, project=project, state=state)
    return IssueComment.objects.create(
        issue=issue, project=project, workspace=workspace, comment_html="<p>c</p>", access="INTERNAL", actor=owner
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestSpaceAssetEntityScope:
    @pytest.mark.parametrize("entity_type", ["ISSUE_ATTACHMENT", "ISSUE_DESCRIPTION", "PAGE_DESCRIPTION"])
    def test_owner_cannot_change_non_comment_asset(self, workspace, project, board, owner, entity_type):
        asset = _asset(workspace, project, owner)
        FileAsset.objects.filter(pk=asset.pk).update(entity_type=entity_type)
        client = _client(owner)
        url = DELETE_URL.format(anchor=board.anchor, pk=asset.id)

        assert client.delete(url).status_code == status.HTTP_404_NOT_FOUND
        assert client.patch(url, {"attributes": {"name": "x"}}, format="json").status_code == status.HTTP_404_NOT_FOUND
        asset.refresh_from_db()
        assert asset.is_deleted is False and asset.attributes["name"] == "owned.pdf"

    def test_owner_cannot_restore_non_comment_asset(self, workspace, project, board, owner):
        asset = _asset(workspace, project, owner, is_deleted=True)
        FileAsset.all_objects.filter(pk=asset.pk).update(entity_type="ISSUE_ATTACHMENT")
        response = _client(owner).post(RESTORE_URL.format(anchor=board.anchor, pk=asset.id))
        assert response.status_code == status.HTTP_404_NOT_FOUND
        asset.refresh_from_db()
        assert asset.is_deleted is True

    def test_owner_cannot_delete_asset_of_internal_comment(self, workspace, project, board, owner, internal_comment):
        asset = _asset(workspace, project, owner)
        FileAsset.objects.filter(pk=asset.pk).update(comment_id=internal_comment.id)
        response = _client(owner).delete(DELETE_URL.format(anchor=board.anchor, pk=asset.id))
        assert response.status_code == status.HTTP_404_NOT_FOUND
        asset.refresh_from_db()
        assert asset.is_deleted is False

    def test_bulk_does_not_move_asset_off_internal_comment(self, workspace, project, board, owner, internal_comment):
        """Moving it to an own EXTERNAL comment would publish it and make it deletable."""
        board.is_comments_enabled = True
        board.save(update_fields=["is_comments_enabled"])
        external_comment = IssueComment.objects.create(
            issue=internal_comment.issue,
            project=project,
            workspace=workspace,
            comment_html="<p>c</p>",
            access="EXTERNAL",
            actor=owner,
        )
        asset = _asset(workspace, project, owner)
        FileAsset.objects.filter(pk=asset.pk).update(comment_id=internal_comment.id)
        client = _client(owner)
        response = client.post(
            BULK_URL.format(anchor=board.anchor, entity_id=external_comment.id),
            {"asset_ids": [str(asset.id)]},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        response = client.delete(DELETE_URL.format(anchor=board.anchor, pk=asset.id))
        assert response.status_code == status.HTTP_404_NOT_FOUND
        asset.refresh_from_db()
        assert asset.comment_id == internal_comment.id and asset.is_deleted is False
