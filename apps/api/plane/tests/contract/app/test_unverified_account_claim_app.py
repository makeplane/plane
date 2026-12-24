# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The first proof of an account's mailbox ends the access of whoever signed it up.

Anyone can password-sign-up an email they don't own. Before the fix, the owner's first magic code,
OAuth or password-reset sign-in verified the account but left the sign-up password, its sessions
and its API tokens working.
"""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import smart_bytes
from django.utils.http import urlsafe_base64_encode

from plane.db.models import APIToken, User
from plane.license.models import Instance, InstanceAdmin
from plane.settings.redis import redis_instance

EMAIL = "claimed@plane.so"
SIGNUP_PASSWORD = "Sign-up-pass-123!"
ME_URL = "/api/users/me/"


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


@pytest.fixture(autouse=True)
def _clean_state():
    cache.delete_pattern("throttle_authentication_*")
    redis_instance().delete(f"magic_{EMAIL}", *redis_instance().scan_iter(f"*magic_{EMAIL}*"))
    yield
    cache.delete_pattern("throttle_authentication_*")


@pytest.fixture
def setup_instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture
def signed_up(db, setup_instance):
    """An unverified password account with a live session and an API token, as an attacker leaves it."""
    user = User.objects.create(email=EMAIL, username="claimed")
    user.set_password(SIGNUP_PASSWORD)
    user.save()
    client = browser()
    response = client.post(reverse("sign-in"), {"email": EMAIL, "password": SIGNUP_PASSWORD})
    assert "error_code" not in response.url
    assert client.get(ME_URL).status_code == 200
    return user, client, APIToken.objects.create(user=user)


@patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
def magic_sign_in(_mock):
    redis_instance().delete(f"magic_{EMAIL}", *redis_instance().scan_iter(f"*magic_{EMAIL}*"))
    browser().post(reverse("magic-generate"), {"email": EMAIL}, content_type="application/json")
    code = json.loads(redis_instance().get(f"magic_{EMAIL}"))["token"]
    client = browser()
    response = client.post(reverse("magic-sign-in"), {"email": EMAIL, "code": code})
    assert "error_code" not in response.url
    return client


def assert_access(user, old_client, token, kept):
    user.refresh_from_db()
    token.refresh_from_db()
    assert user.check_password(SIGNUP_PASSWORD) is kept
    assert (old_client.get(ME_URL).status_code == 200) is kept
    assert token.is_active is kept


@pytest.mark.contract
@pytest.mark.django_db
class TestUnverifiedAccountClaim:
    def test_magic_sign_in_ends_sign_up_access(self, signed_up):
        user, old_client, token = signed_up

        new_client = magic_sign_in()

        assert_access(user, old_client, token, kept=False)
        assert user.is_email_verified is True
        assert new_client.get(ME_URL).status_code == 200
        # the owner's token list shows the deactivated token as inactive
        tokens = new_client.get("/api/users/api-tokens/").json()
        assert [t["is_active"] for t in tokens if t["id"] == str(token.id)] == [False]

    def test_verified_account_keeps_its_access(self, signed_up):
        user, old_client, token = signed_up
        User.objects.filter(id=user.id).update(is_email_verified=True)

        magic_sign_in()

        assert_access(user, old_client, token, kept=True)

    def test_instance_admin_keeps_its_access(self, signed_up, setup_instance):
        user, old_client, token = signed_up
        InstanceAdmin.objects.create(user=user, instance=setup_instance)

        magic_sign_in()

        assert_access(user, old_client, token, kept=True)

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_ends_sign_up_access(self, signed_up, prefix):
        user, old_client, token = signed_up

        response = reset_password(user, prefix)

        assert "error_code" not in response.url
        assert_access(user, old_client, token, kept=False)
        assert user.check_password(NEW_PASSWORD) and user.is_email_verified

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_keeps_instance_admin_tokens(self, signed_up, setup_instance, prefix):
        user, _, token = signed_up
        InstanceAdmin.objects.create(user=user, instance=setup_instance)

        reset_password(user, prefix)

        # sessions end on any password change; the claim cleanup's token revocation is skipped
        token.refresh_from_db()
        assert token.is_active
        user.refresh_from_db()
        assert user.check_password(NEW_PASSWORD) and user.is_email_verified

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_failed_cleanup_leaves_account_unverified(self, signed_up, prefix):
        user, _, _ = signed_up
        view = "app" if prefix == "/auth/" else "space"

        with patch(
            f"plane.authentication.views.{view}.password_management.end_unverified_access",
            side_effect=RuntimeError,
        ):
            with pytest.raises(RuntimeError):
                reset_password(user, prefix)

        user.refresh_from_db()
        assert user.is_email_verified is False


NEW_PASSWORD = "Owner-chosen-456!"


def reset_password(user, prefix):
    user.refresh_from_db()  # the token hashes last_login, which the sign-in changed
    uidb64 = urlsafe_base64_encode(smart_bytes(user.id))
    reset_token = PasswordResetTokenGenerator().make_token(user)
    return browser().post(
        f"{prefix}reset-password/{uidb64}/{reset_token}/",
        {"password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
    )
