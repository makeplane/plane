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
from rest_framework.test import APIClient

from plane.authentication.rate_limit import AuthenticationThrottle
from plane.db.models import User, WorkspaceMember, WorkspaceMemberInvite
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


def _clear_magic_keys(email):
    """Redis outlives the test database: start from no code and no issue count."""
    ri = redis_instance()
    ri.delete(f"magic_{email}", *ri.scan_iter(f"*magic_{email}*"))


def _request_code(url_name, email):
    return Client().post(reverse(url_name), {"email": email}, content_type="application/json")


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

    def test_password_sign_up_by_a_mixed_case_invitee_with_the_token_is_allowed(self, workspace):
        # The public API stores the invite as typed, while sign-up lowercases the email
        invite = WorkspaceMemberInvite.objects.create(
            workspace=workspace, email="Mixed.Invitee@plane.so", token="mixed-token", role=15
        )

        response = _password_sign_up("mixed.invitee@plane.so", _link(invite, invite.token))

        assert _error_code(response) is None
        assert User.objects.filter(email="mixed.invitee@plane.so").exists()

    def test_magic_code_sign_up_by_a_mixed_case_invitee_is_allowed(self, workspace):
        WorkspaceMemberInvite.objects.create(workspace=workspace, email="Mixed.Invitee@plane.so", token="mixed-token")
        ri = redis_instance()
        _clear_magic_keys("mixed.invitee@plane.so")
        with patch("plane.bgtasks.magic_link_code_task.magic_link.delay"):
            Client().post(
                reverse("magic-generate"), {"email": "mixed.invitee@plane.so"}, content_type="application/json"
            )
        code = json.loads(ri.get("magic_mixed.invitee@plane.so"))["token"]

        response = Client(HTTP_USER_AGENT="Mozilla/5.0").post(
            reverse("magic-sign-up"), {"email": "mixed.invitee@plane.so", "code": code}
        )

        assert _error_code(response) is None
        assert User.objects.filter(email="mixed.invitee@plane.so").exists()

    def test_mixed_case_invitee_who_signs_up_ends_up_a_workspace_member(self, workspace):
        invite = WorkspaceMemberInvite.objects.create(
            workspace=workspace, email="Mixed.Invitee@plane.so", token="mixed-token", role=15
        )
        ri = redis_instance()
        _clear_magic_keys("mixed.invitee@plane.so")
        with patch("plane.bgtasks.magic_link_code_task.magic_link.delay"):
            Client().post(
                reverse("magic-generate"), {"email": "mixed.invitee@plane.so"}, content_type="application/json"
            )
        code = json.loads(ri.get("magic_mixed.invitee@plane.so"))["token"]
        Client(HTTP_USER_AGENT="Mozilla/5.0").post(
            reverse("magic-sign-up"), {"email": "mixed.invitee@plane.so", "code": code}
        )
        user = User.objects.get(email="mixed.invitee@plane.so")
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.post(reverse("user-workspace-invitations"), {"invitations": [str(invite.id)]}, format="json")

        assert response.status_code == 204
        assert WorkspaceMember.objects.filter(workspace=workspace, member=user, is_active=True).exists()

    def test_uninvited_email_is_rejected(self):
        response = _password_sign_up("nobody@plane.so")

        assert _error_code(response) == "5015"
        assert not User.objects.filter(email="nobody@plane.so").exists()

    def test_magic_code_sign_up_by_an_invitee_is_allowed(self, invite):
        ri = redis_instance()
        _clear_magic_keys(INVITEE_EMAIL)
        with patch("plane.bgtasks.magic_link_code_task.magic_link.delay"):
            Client().post(reverse("magic-generate"), {"email": INVITEE_EMAIL}, content_type="application/json")
        code = json.loads(ri.get(f"magic_{INVITEE_EMAIL}"))["token"]

        response = Client(HTTP_USER_AGENT="Mozilla/5.0").post(
            reverse("magic-sign-up"), {"email": INVITEE_EMAIL, "code": code}
        )

        assert _error_code(response) is None
        assert User.objects.get(email=INVITEE_EMAIL).is_email_verified is True


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["magic-generate", "space-magic-generate"])
class TestSignUpDisabledMagicCode:
    UNINVITED = "uninvited@plane.so"
    MEMBER = "member@plane.so"

    @pytest.fixture(autouse=True)
    def magic_link(self, db):
        User.objects.create(email=self.MEMBER, username=uuid.uuid4().hex)
        for email in [self.UNINVITED, self.MEMBER, INVITEE_EMAIL]:
            _clear_magic_keys(email)
        with patch("plane.bgtasks.magic_link_code_task.magic_link.delay") as delay:
            yield delay

    def test_uninvited_email_is_sent_nothing_and_answered_like_an_account(self, url_name, magic_link):
        response = _request_code(url_name, self.UNINVITED)

        assert (response.status_code, response.json()) == (200, {"key": f"magic_{self.UNINVITED}"})
        magic_link.assert_not_called()

    @pytest.mark.parametrize("email", [MEMBER, INVITEE_EMAIL])
    def test_account_or_invitee_is_sent_a_code(self, url_name, email, invite, magic_link):
        response = _request_code(url_name, email)

        assert (response.status_code, response.json()) == (200, {"key": f"magic_{email}"})
        assert magic_link.call_args.args[0] == email

    def test_mixed_case_invitee_is_sent_a_code(self, url_name, workspace, magic_link):
        # The public API stores the invite as typed; the endpoints lowercase the request
        WorkspaceMemberInvite.objects.create(workspace=workspace, email="Mixed.Invitee@plane.so", token="mixed-token")
        _clear_magic_keys("mixed.invitee@plane.so")

        response = _request_code(url_name, "mixed.invitee@plane.so")

        assert (response.status_code, response.json()) == (200, {"key": "magic_mixed.invitee@plane.so"})
        assert magic_link.call_args.args[0] == "mixed.invitee@plane.so"

    def test_uninvited_email_is_sent_a_code_when_sign_up_is_enabled(self, url_name, magic_link, monkeypatch):
        monkeypatch.setenv("ENABLE_SIGNUP", "1")

        assert _request_code(url_name, self.UNINVITED).status_code == 200

        assert magic_link.call_args.args[0] == self.UNINVITED

    def test_request_limit_answers_an_uninvited_email_like_an_account(self, url_name, monkeypatch):
        monkeypatch.setattr(AuthenticationThrottle, "rate", "1000/minute")

        def refusal(email):
            responses = [_request_code(url_name, email) for _ in range(5)]
            assert [r.status_code for r in responses] == [200, 200, 200, 200, 400]
            return responses[-1].json()["error_code"]

        assert refusal(self.UNINVITED) == refusal(self.MEMBER)
