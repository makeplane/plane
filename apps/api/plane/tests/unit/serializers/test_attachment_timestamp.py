# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from plane.app.serializers.issue import IssueAttachmentLiteSerializer, IssueAttachmentSerializer
from plane.db.models import FileAsset, Workspace


@pytest.mark.unit
@pytest.mark.parametrize("serializer", [IssueAttachmentLiteSerializer, IssueAttachmentSerializer])
def test_work_item_attachment_returns_original_timestamp(serializer):
    uploaded = datetime(2026, 1, 1, 10, 30, tzinfo=UTC)
    attachment = FileAsset(
        workspace=Workspace(id=uuid4(), slug="example"),
        project_id=uuid4(),
        issue_id=uuid4(),
        entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        created_at=uploaded,
        updated_at=datetime(2026, 2, 1, tzinfo=UTC),
    )

    assert datetime.fromisoformat(serializer(attachment).data["created_at"]) == uploaded
