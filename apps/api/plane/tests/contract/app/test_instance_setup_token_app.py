# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance setup form needs the one-time token that register_instance prints in the API log."""

import re
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from plane.authentication.rate_limit import AuthenticationThrottle
from plane.db.models import User
from plane.license.management.commands import register_instance as register_instance_command
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration

SETUP_URL = "/api/instances/admins/sign-up/"
EMAIL = "setup@plane.so"
TOKEN_KEY = "INSTANCE_SETUP_TOKEN"


@pytest.fixture(autouse=True)
def _clean_throttle():
    cache.delete_pattern("throttle_authentication_*")
    yield
    cache.delete_pattern("throttle_authentication_*")


def start_api():
    """Run the registration step of the API entrypoint and return the setup token it printed, if any."""
    out = StringIO()
    with (
        patch.object(register_instance_command.requests, "get", side_effect=ConnectionError),
        patch.object(register_instance_command.push_instance_metrics, "delay"),
    ):
        call_command("register_instance", "machine-signature", stdout=out)
    tokens = re.findall(r"Setup token.*: (\S+)$", out.getvalue(), re.MULTILINE)
    assert len(tokens) <= 1
    return tokens[0] if tokens else None


def create_instance(**fields):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        **fields,
    )


def submit(token=None, **fields):
    data = {"email": EMAIL, "password": "Str0ng-Pass!42", "first_name": "Setup", **fields}
    if token is not None:
        data["setup_token"] = token
    return Client(HTTP_USER_AGENT="Mozilla/5.0").post(SETUP_URL, data).url


def stored_tokens():
    return InstanceConfiguration.all_objects.filter(key=TOKEN_KEY)


@pytest.mark.contract
@pytest.mark.django_db
class TestInstanceSetupToken:
    def test_setup_succeeds_with_the_printed_token(self):
        token = start_api()
        assert token

        # copied with surrounding whitespace
        assert submit(f" {token}\n").endswith("general/")

        assert InstanceAdmin.objects.get().user.email == EMAIL
        assert Instance.objects.get().is_setup_done
        assert not stored_tokens().exists()

    @pytest.mark.parametrize("token", [None, "", "wrong", "tökén"])
    def test_setup_refuses_missing_or_wrong_token(self, token):
        printed = start_api()

        url = submit(token)

        assert "INVALID_SETUP_TOKEN" in url and "error_code=5195" in url
        assert not User.objects.filter(email=EMAIL).exists()
        assert not Instance.objects.get().is_setup_done
        assert submit(printed).endswith("general/")

    @pytest.mark.parametrize("stored", [None, ""])
    def test_setup_refuses_every_token_when_none_is_stored(self, stored):
        create_instance()
        if stored is not None:
            InstanceConfiguration.objects.create(key=TOKEN_KEY, value=stored, category="SETUP")

        assert "INVALID_SETUP_TOKEN" in submit("")
        assert "INVALID_SETUP_TOKEN" in submit("anything")

    def test_token_works_for_one_setup_only(self):
        token = start_api()

        def finish_other_setup(_password):
            stored_tokens().delete()
            return True

        # Another setup used the token after this request checked it
        with patch("plane.license.api.views.admin.is_password_strong", side_effect=finish_other_setup):
            url = submit(token)

        assert "ADMIN_ALREADY_EXIST" in url
        assert not User.objects.filter(email=EMAIL).exists()

    def test_error_redirect_never_contains_the_token(self):
        token = start_api()

        url = submit(token, password="weak")

        assert "PASSWORD_TOO_WEAK" in url
        assert token not in url
        assert submit(token).endswith("general/")

    def test_token_attempts_are_rate_limited(self):
        token = start_api()
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            assert "INVALID_SETUP_TOKEN" in submit("wrong")
            assert "RATE_LIMIT_EXCEEDED" in submit(token)

    def test_every_api_start_prints_the_same_token(self):
        token = start_api()

        assert token
        assert start_api() == token

    def test_instance_registered_by_an_older_version_gets_a_token(self):
        create_instance()

        token = start_api()

        assert token
        assert submit(token).endswith("general/")

    @pytest.mark.parametrize("has_admin_only", [False, True])
    def test_instance_that_is_already_set_up_gets_no_token(self, create_user, has_admin_only):
        instance = create_instance(is_setup_done=not has_admin_only)
        if has_admin_only:
            InstanceAdmin.objects.create(user=create_user, instance=instance)

        assert start_api() is None
        assert not stored_tokens().exists()
        assert "ADMIN_ALREADY_EXIST" in submit("anything")
