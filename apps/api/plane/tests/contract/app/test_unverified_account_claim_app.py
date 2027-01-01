# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The first proof of an account's mailbox ends the access of whoever signed it up.

Anyone can password-sign-up an email they don't own. Before the fix, the owner's first magic code,
OAuth or password-reset sign-in verified the account but left the sign-up password, its sessions
and its API tokens working.
"""

import json
import os
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import smart_bytes
from django.utils.http import urlsafe_base64_encode

from plane.authentication.provider.oauth.google import GoogleOAuthProvider
from plane.bgtasks.deletion_task import hard_delete
from plane.db.models import APIToken, User
from plane.license.models import Instance, InstanceAdmin
from plane.license.utils.setup_token import get_or_create_setup_token
from plane.settings.redis import redis_instance

EMAIL = "claimed@plane.so"
SIGNUP_PASSWORD = "Sign-up-pass-123!"
ME_URL = "/api/users/me/"
ADMIN_ME_URL = "/api/instances/admins/me/"
SETUP_EMAIL = "setup@plane.so"


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


def clear_magic_codes(email):
    ri = redis_instance()
    for key in ri.scan_iter(f"*magic_{email}*"):
        ri.delete(key)


@pytest.fixture(autouse=True)
def _clean_state():
    cache.delete_pattern("throttle_authentication_*")
    clear_magic_codes(EMAIL)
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


@pytest.fixture
def setup_admin(setup_instance):
    """The admin created by the instance setup form, signed in to god-mode."""
    Instance.objects.update(is_setup_done=False)
    client = browser()
    response = client.post(
        "/api/instances/admins/sign-up/",
        {
            "email": SETUP_EMAIL,
            "password": SIGNUP_PASSWORD,
            "first_name": "Setup",
            "setup_token": get_or_create_setup_token(),
        },
    )
    assert "error_code" not in response.url
    return User.objects.get(email=SETUP_EMAIL), client


@contextmanager
def verified_during_promotion():
    """These tests need an admin with an unverified email, however promotion itself treats such an account."""
    User.objects.filter(email=EMAIL).update(is_email_verified=True)
    yield
    User.objects.filter(email=EMAIL).update(is_email_verified=False)


def promote_by_command(_setup_client=None):
    with verified_during_promotion():
        call_command("create_instance_admin", EMAIL)


def promote_by_api(setup_client):
    with verified_during_promotion():
        response = setup_client.post("/api/instances/admins/", {"email": EMAIL}, content_type="application/json")
    assert response.status_code == 201


def add_admin_of_older_version():
    """An admin row from before the setup form marked its admin."""
    InstanceAdmin.objects.create(user=User.objects.get(email=EMAIL), instance=Instance.objects.get())


def admin_sign_in(email, password):
    client = browser()
    client.post("/api/instances/admins/sign-in/", {"email": email, "password": password})
    return client


@patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
def magic_sign_in(_mock, email=EMAIL):
    clear_magic_codes(email)
    browser().post(reverse("magic-generate"), {"email": email}, content_type="application/json")
    code = json.loads(redis_instance().get(f"magic_{email}"))["token"]
    client = browser()
    response = client.post(reverse("magic-sign-in"), {"email": email, "code": code})
    assert "error_code" not in response.url
    return client


def google_sign_in():
    client = browser()
    session = client.session
    session["state"] = "state"
    session.save()
    profile = {"id": "1", "email": EMAIL, "verified_email": True}
    google_config = {"IS_GOOGLE_ENABLED": "1", "GOOGLE_CLIENT_ID": "id", "GOOGLE_CLIENT_SECRET": "secret"}
    with (
        patch.dict(os.environ, google_config),
        patch.object(GoogleOAuthProvider, "get_user_token", return_value={"access_token": "token"}),
        patch.object(GoogleOAuthProvider, "get_user_response", return_value=profile),
    ):
        response = client.get(reverse("google-callback"), {"code": "code", "state": "state"})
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

    @pytest.mark.parametrize("sign_in", [magic_sign_in, google_sign_in])
    @pytest.mark.parametrize("add_admin", [promote_by_command, add_admin_of_older_version])
    def test_first_admin_not_added_by_the_setup_form_is_not_exempt(self, signed_up, add_admin, sign_in):
        user, old_client, token = signed_up
        add_admin()

        new_client = sign_in()

        assert_access(user, old_client, token, kept=False)
        assert_sets_new_god_mode_password(new_client)

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_ends_sign_up_access(self, signed_up, prefix):
        user, old_client, token = signed_up

        response = reset_password(user, prefix)

        assert "error_code" not in response.url
        assert_access(user, old_client, token, kept=False)
        assert user.check_password(NEW_PASSWORD) and user.is_email_verified

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_of_admin_of_older_version(self, signed_up, prefix):
        user, old_client, token = signed_up
        add_admin_of_older_version()

        reset_password(user, prefix)

        assert_access(user, old_client, token, kept=False)
        assert admin_sign_in(EMAIL, NEW_PASSWORD).get(ADMIN_ME_URL).status_code == 200

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_keeps_setup_admin_tokens(self, setup_admin, prefix):
        user, _ = setup_admin
        token = APIToken.objects.create(user=user)

        reset_password(user, prefix)

        # sessions end on any password change; the claim cleanup's token revocation is skipped
        token.refresh_from_db()
        assert token.is_active
        user.refresh_from_db()
        assert user.check_password(NEW_PASSWORD) and user.is_email_verified

    def test_setup_admin_keeps_its_access(self, setup_admin, signed_up):
        user, god_mode = setup_admin
        promote_by_command()

        magic_sign_in(email=SETUP_EMAIL)

        user.refresh_from_db()
        assert user.is_email_verified
        assert god_mode.get(ADMIN_ME_URL).status_code == 200
        assert admin_sign_in(SETUP_EMAIL, SIGNUP_PASSWORD).get(ADMIN_ME_URL).status_code == 200

    @pytest.mark.parametrize("promote", [promote_by_command, promote_by_api])
    def test_magic_sign_in_ends_promoted_admin_sign_up_access(self, setup_admin, signed_up, promote):
        user, old_client, token = signed_up
        promote(setup_admin[1])
        old_god_mode = admin_sign_in(EMAIL, SIGNUP_PASSWORD)
        assert old_god_mode.get(ADMIN_ME_URL).status_code == 200

        new_client = magic_sign_in()

        assert_access(user, old_client, token, kept=False)
        assert old_god_mode.get(ADMIN_ME_URL).status_code == 401
        assert admin_sign_in(EMAIL, SIGNUP_PASSWORD).get(ADMIN_ME_URL).status_code == 401
        assert_sets_new_god_mode_password(new_client)

    def test_god_mode_sign_in_does_not_undo_a_proof_made_meanwhile(self, setup_admin, signed_up):
        user, _, _ = signed_up
        promote_by_command()
        check_password = User.check_password

        def check_then_prove(account, raw_password):
            matches = check_password(account, raw_password)
            magic_sign_in()
            return matches

        with patch.object(User, "check_password", check_then_prove):
            god_mode = admin_sign_in(EMAIL, SIGNUP_PASSWORD)

        user.refresh_from_db()
        assert not user.check_password(SIGNUP_PASSWORD)
        assert user.is_email_verified and user.is_password_autoset
        assert god_mode.get(ADMIN_ME_URL).status_code == 401

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_ends_promoted_admin_sign_up_access(self, setup_admin, signed_up, prefix):
        user, old_client, token = signed_up
        promote_by_command()

        reset_password(user, prefix)

        assert_access(user, old_client, token, kept=False)
        assert admin_sign_in(EMAIL, NEW_PASSWORD).get(ADMIN_ME_URL).status_code == 200

    @pytest.mark.parametrize("purged", [False, True])
    def test_no_admin_is_exempt_once_the_setup_admin_is_removed(self, setup_admin, signed_up, purged):
        user, old_client, token = signed_up
        promote_by_command()
        removed = InstanceAdmin.all_objects.filter(user=setup_admin[0])
        removed.update(deleted_at=timezone.now() - timedelta(days=settings.HARD_DELETE_AFTER_DAYS + 1))
        if purged:
            hard_delete()
        assert removed.exists() != purged

        magic_sign_in()
        magic_sign_in(email=SETUP_EMAIL)

        assert_access(user, old_client, token, kept=False)
        setup_admin[0].refresh_from_db()
        assert not setup_admin[0].check_password(SIGNUP_PASSWORD)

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


def assert_sets_new_god_mode_password(client):
    """The account is still an admin: a new password, set from the app without any email, opens god-mode."""
    response = client.post("/auth/set-password/", {"password": NEW_PASSWORD}, content_type="application/json")
    assert response.status_code == 200
    assert admin_sign_in(EMAIL, NEW_PASSWORD).get(ADMIN_ME_URL).status_code == 200


def reset_password(user, prefix):
    user.refresh_from_db()  # the token hashes last_login, which the sign-in changed
    uidb64 = urlsafe_base64_encode(smart_bytes(user.id))
    reset_token = PasswordResetTokenGenerator().make_token(user)
    return browser().post(
        f"{prefix}reset-password/{uidb64}/{reset_token}/",
        {"password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
    )
