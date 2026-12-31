# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The work item update email shows an actor's avatar only when it is an asset uploaded to this instance.

Any other stored avatar text (a provider picture address, a value such as ``@other-host/x.png``)
or no avatar at all renders the initial instead, so no image address is built from that text.
"""

import re
from unittest.mock import MagicMock, patch

import pytest
from django.core import mail

from plane.bgtasks.email_notification_task import send_email_notification
from plane.db.models import FileAsset, Issue, Project, User

BASE_API = "https://plane.example.com"
TASK_MODULE = "plane.bgtasks.email_notification_task"
# The template's avatar image; the social icons of the same size also carry a style attribute.
AVATAR_IMG_RE = re.compile(r'<img src="([^"]*)" width="25" height="25" border="0" />')
INITIAL_RE = re.compile(r">\s*Q\s*</span>")

# "comment" and "mention" fill the comments block, any other field the activity block.
FIELDS = [
    pytest.param("comment", "Who is working on this?", id="comment"),
    pytest.param("mention", "<p>pinging you on this</p>", id="mention"),
    pytest.param("name", "Renamed work item", id="activity-change"),
]


@pytest.fixture
def issue(workspace, create_user):
    project = Project.objects.create(name="Avatar", identifier="AV", workspace=workspace, created_by=create_user)
    return Issue.objects.create(name="Avatar email", project=project, workspace=workspace, created_by=create_user)


@pytest.fixture
def actor(db):
    return User.objects.create(email="actor@plane.so", username="actor", first_name="Quinn")


def _render(issue, actor, receiver, field, new_value):
    redis = MagicMock()
    redis.get.return_value = BASE_API.encode()
    notification_data = {
        str(actor.id): [
            {
                "issue_activity": {
                    "field": field,
                    "old_value": "",
                    "new_value": new_value,
                    "activity_time": "2026-12-01T10:00:00Z",
                }
            }
        ]
    }
    email_configuration = ("smtp.test.invalid", "user", "password", "587", "1", "0", "Plane <team@plane.so>")
    with (
        patch(f"{TASK_MODULE}.redis_instance", return_value=redis),
        patch(f"{TASK_MODULE}.get_email_configuration", return_value=email_configuration),
    ):
        send_email_notification(str(issue.id), notification_data, str(receiver.id), [])

    # The task swallows its errors, so make sure an email was built before checking what it holds.
    assert len(mail.outbox) == 1
    return mail.outbox[0].alternatives[0][0]


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.parametrize("field,new_value", FIELDS)
class TestActorAvatarInEmail:
    def test_uploaded_avatar_uses_instance_address(self, issue, actor, create_user, field, new_value):
        asset = FileAsset.objects.create(
            attributes={"name": "avatar.png", "type": "image/png", "size": 1024},
            asset="avatar.png",
            size=1024,
            user=actor,
            entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
        )
        # A provider sign-in that uploaded the picture also keeps its address in the text field.
        User.objects.filter(pk=actor.pk).update(avatar_asset=asset, avatar="https://avatars.provider.example/u/1.png")
        actor.refresh_from_db()

        html = _render(issue, actor, create_user, field, new_value)

        assert AVATAR_IMG_RE.findall(html) == [f"{BASE_API}/api/assets/v2/static/{asset.id}/"]
        assert "provider.example" not in html

    @pytest.mark.parametrize(
        "stored",
        ["https://avatars.provider.example/u/1.png", "@other-host.example/x.png", "//other-host.example/x.png"],
    )
    def test_stored_avatar_text_falls_back_to_initial(self, issue, actor, create_user, field, new_value, stored):
        User.objects.filter(pk=actor.pk).update(avatar=stored)
        actor.refresh_from_db()

        html = _render(issue, actor, create_user, field, new_value)

        assert AVATAR_IMG_RE.findall(html) == []
        assert "provider.example" not in html
        assert "other-host.example" not in html
        assert INITIAL_RE.search(html)

    def test_no_avatar_falls_back_to_initial(self, issue, actor, create_user, field, new_value):
        html = _render(issue, actor, create_user, field, new_value)

        assert AVATAR_IMG_RE.findall(html) == []
        assert INITIAL_RE.search(html)
