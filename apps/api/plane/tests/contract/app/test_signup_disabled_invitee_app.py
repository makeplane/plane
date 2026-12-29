# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
With sign up disabled, only an invitee can sign up, and the sign-up has to
prove the address is theirs. A password sign-up proves it with the invite
link's token, which the form carries as next_path; a magic code proves it by
itself. An invited address alone is not enough.
"""

import json
import uuid
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from plane.db.models import User, WorkspaceMemberInvite
from plane.license.models import Instance
from plane.settings.redis import redis_instance

INVITEE_EMAIL = "invitee@plane.so"
PASSWORD = "a-Much-Stronger-Pass-2024!"


@pytest.fixture(autouse=True)
def _signup_disabled(db, monkeypatch):
    cache.delete_pattern("throttle_authentication_*")
    monkeypatch.setenv("ENABLE_SIGNUP", "0")
    Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    yield
    cache.delete_pattern("throttle_authentication_*")


@pytest.fixture
def invite(workspace):
    return WorkspaceMemberInvite.objects.create(workspace=workspace, email=INVITEE_EMAIL, token="invite-token", role=15)


def _link(invite, token):
    return f"/workspace-invitations/?invitation_id={invite.id}&slug={invite.workspace.slug}&token={token}"


def _error_code(response):
    return parse_qs(urlparse(response.url).query).get("error_code", [None])[0]


def _password_sign_up(email, next_path=None):
    data = {"email": email, "password": PASSWORD}
    if next_path is not None:
        data["next_path"] = next_path
    return Client(HTTP_USER_AGENT="Mozilla/5.0").post(reverse("sign-up"), data)


@pytest.mark.contract
@pytest.mark.django_db
class TestSignUpDisabledInvitee:
    def test_password_sign_up_with_the_invite_token_is_allowed(self, invite):
        response = _password_sign_up(INVITEE_EMAIL, _link(invite, invite.token))

        assert _error_code(response) is None
        assert User.objects.filter(email=INVITEE_EMAIL).exists()

    @pytest.mark.parametrize("token", [None, "", "wrong-token"])
    def test_password_sign_up_without_the_invite_token_is_rejected(self, invite, token):
        response = _password_sign_up(INVITEE_EMAIL, None if token is None else _link(invite, token))

        assert _error_code(response) == "5015"
        assert not User.objects.filter(email=INVITEE_EMAIL).exists()

    def test_another_invites_token_does_not_admit_a_different_email(self, workspace, invite):
        response = _password_sign_up("squatter@plane.so", _link(invite, invite.token))

        assert _error_code(response) == "5015"
        assert not User.objects.filter(email="squatter@plane.so").exists()

    def test_uninvited_email_is_rejected(self):
        response = _password_sign_up("nobody@plane.so")

        assert _error_code(response) == "5015"
        assert not User.objects.filter(email="nobody@plane.so").exists()

    def test_magic_code_sign_up_by_an_invitee_is_allowed(self, invite):
        ri = redis_instance()
        ri.delete(f"magic_{INVITEE_EMAIL}", *ri.scan_iter(f"*magic_{INVITEE_EMAIL}*"))
        with patch("plane.bgtasks.magic_link_code_task.magic_link.delay"):
            Client().post(reverse("magic-generate"), {"email": INVITEE_EMAIL}, content_type="application/json")
        code = json.loads(ri.get(f"magic_{INVITEE_EMAIL}"))["token"]

        response = Client(HTTP_USER_AGENT="Mozilla/5.0").post(
            reverse("magic-sign-up"), {"email": INVITEE_EMAIL, "code": code}
        )

        assert _error_code(response) is None
        assert User.objects.get(email=INVITEE_EMAIL).is_email_verified is True
