# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.authentication.provider.credentials.magic_code import MagicCodeProvider
from plane.authentication.rate_limit import AuthenticationThrottle
from plane.db.models import Session, User

NEW_EMAIL = "changed@plane.so"
# create_user is an unverified account with this password, so it confirms the change with it
PASSWORD = "test-password"
CODES_PER_TARGET = 5


def _clear_request_throttles():
    cache.delete_pattern("throttle_authentication_*")
    cache.delete_pattern("throttle_email_verification_*")


@pytest.fixture(autouse=True)
def _clear_throttle_state():
    _clear_request_throttles()
    cache.delete_pattern("email_update_issued:*")
    cache.delete_pattern("email_update_guesses:*")
    cache.delete_pattern("email_update_current_guesses:*")
    yield
    _clear_request_throttles()
    cache.delete_pattern("email_update_issued:*")
    cache.delete_pattern("email_update_guesses:*")
    cache.delete_pattern("email_update_current_guesses:*")


@pytest.fixture
def mock_email_tasks():
    with (
        patch("plane.app.views.user.base.send_email_update_magic_code.delay") as send_code,
        patch("plane.app.views.user.base.send_email_update_confirmation.delay"),
    ):
        yield send_code


def _generate_code(client, send_code, email=NEW_EMAIL):
    response = client.post(reverse("user-email-verify-code"), {"email": email}, format="json")
    assert response.status_code == status.HTTP_200_OK
    return send_code.call_args.args[1]


def _wrong_code(code):
    return "100000" if code != "100000" else "100001"


def _spend_guess_budget(client, send_code, email=NEW_EMAIL):
    """Enter 20 wrong codes from one account: 4 codes with MAX_VERIFY_ATTEMPTS tries each."""
    for _ in range(4):
        _clear_request_throttles()
        code = _generate_code(client, send_code, email)
        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            _clear_request_throttles()
            response = client.patch(
                reverse("user-email-update"),
                {"email": email, "code": _wrong_code(code), "current_password": PASSWORD},
                format="json",
            )
            assert response.status_code == status.HTTP_400_BAD_REQUEST
    _clear_request_throttles()


@pytest.mark.contract
class TestUserEmailChangeVerification:
    """The email-change code allows MAX_VERIFY_ATTEMPTS tries and both endpoints are throttled per IP."""

    @pytest.mark.django_db
    def test_code_invalidated_after_max_wrong_attempts(self, session_client, create_user, mock_email_tasks):
        """After MAX_VERIFY_ATTEMPTS wrong codes the issued code no longer verifies."""
        code = _generate_code(session_client, mock_email_tasks)
        url = reverse("user-email-update")

        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            response = session_client.patch(
                url, {"email": NEW_EMAIL, "code": _wrong_code(code), "current_password": PASSWORD}, format="json"
            )
            assert response.status_code == status.HTTP_400_BAD_REQUEST

        response = session_client.patch(
            url, {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        create_user.refresh_from_db()
        assert create_user.email != NEW_EMAIL

    @pytest.mark.django_db
    def test_correct_code_accepted_on_last_attempt(self, session_client, create_user, mock_email_tasks):
        """A correct code on the MAX-th attempt still updates the email."""
        code = _generate_code(session_client, mock_email_tasks)
        url = reverse("user-email-update")

        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 1):
            session_client.patch(
                url, {"email": NEW_EMAIL, "code": _wrong_code(code), "current_password": PASSWORD}, format="json"
            )

        response = session_client.patch(
            url, {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.email == NEW_EMAIL
        # The code was mailed to the new address, so confirming it verifies that address
        assert create_user.is_email_verified is True

    @pytest.mark.django_db
    def test_correct_code_rejected_once_attempts_exhausted(self, session_client, create_user, mock_email_tasks):
        """Attempts are counted before the code is compared, so a used-up budget rejects even the correct code."""
        code = _generate_code(session_client, mock_email_tasks)
        cache.set(
            f"magic_email_update_{create_user.id}_{NEW_EMAIL}:verify_attempts",
            MagicCodeProvider.MAX_VERIFY_ATTEMPTS,
            timeout=600,
        )

        response = session_client.patch(
            reverse("user-email-update"),
            {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        create_user.refresh_from_db()
        assert create_user.email != NEW_EMAIL

    @pytest.mark.django_db
    def test_code_invalidated_after_attempt_is_counted_is_not_compared(
        self, session_client, create_user, mock_email_tasks
    ):
        """The code is read after the attempt is counted, so a concurrent invalidation is honoured."""
        code = _generate_code(session_client, mock_email_tasks)
        code_key = f"magic_email_update_{create_user.id}_{NEW_EMAIL}"
        real_incr = cache.incr

        def incr_then_invalidate(key, *args, **kwargs):
            value = real_incr(key, *args, **kwargs)
            if key == f"{code_key}:verify_attempts":
                # A concurrent request reaches the cap and deletes the code and its counter.
                cache.delete_many([code_key, key])
            return value

        with patch.object(cache, "incr", side_effect=incr_then_invalidate):
            response = session_client.patch(
                reverse("user-email-update"),
                {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD},
                format="json",
            )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        create_user.refresh_from_db()
        assert create_user.email != NEW_EMAIL

    @pytest.mark.django_db
    def test_update_email_throttled(self, session_client, create_user):
        """Code verification from one IP is limited by AuthenticationThrottle."""
        url = reverse("user-email-update")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = session_client.patch(
                url, {"email": NEW_EMAIL, "code": "100000", "current_password": PASSWORD}, format="json"
            )
            assert response.status_code != status.HTTP_429_TOO_MANY_REQUESTS

            response = session_client.patch(
                url, {"email": NEW_EMAIL, "code": "100000", "current_password": PASSWORD}, format="json"
            )
            assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    @pytest.mark.django_db
    def test_generate_code_throttled(self, session_client, create_user, mock_email_tasks):
        """Code generation from one IP is limited by AuthenticationThrottle as well."""
        url = reverse("user-email-verify-code")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = session_client.post(url, {"email": NEW_EMAIL}, format="json")
            assert response.status_code == status.HTTP_200_OK

            response = session_client.post(url, {"email": NEW_EMAIL}, format="json")
            assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    @pytest.mark.django_db
    def test_generate_code_capped_per_target_email(self, mock_email_tasks):
        """Codes issued for one address are capped across accounts, independent of request throttles."""
        url = reverse("user-email-verify-code")

        def request_from_new_account(index):
            _clear_request_throttles()
            client = APIClient()
            user = User.objects.create(username=f"requester{index}", email=f"requester{index}@plane.so")
            client.force_authenticate(user=user)
            return client.post(url, {"email": NEW_EMAIL}, format="json")

        for index in range(CODES_PER_TARGET):
            assert request_from_new_account(index).status_code == status.HTTP_200_OK

        response = request_from_new_account(CODES_PER_TARGET)
        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert mock_email_tasks.call_count == CODES_PER_TARGET


@pytest.mark.contract
class TestUserEmailChangeGuessBudget:
    """Guesses are capped per account, across codes and addresses; issuing a new code does not reset the cap."""

    @pytest.mark.django_db
    def test_code_is_eight_digits(self, session_client, create_user, mock_email_tasks):
        code = _generate_code(session_client, mock_email_tasks)
        assert len(code) == 8 and code.isdigit()

    @pytest.mark.django_db
    def test_new_codes_do_not_reset_guess_budget(self, session_client, create_user, mock_email_tasks):
        url = reverse("user-email-update")
        for _ in range(4):
            _clear_request_throttles()
            code = _generate_code(session_client, mock_email_tasks)
            for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
                _clear_request_throttles()
                session_client.patch(
                    url, {"email": NEW_EMAIL, "code": _wrong_code(code), "current_password": PASSWORD}, format="json"
                )

        _clear_request_throttles()
        code = _generate_code(session_client, mock_email_tasks)
        _clear_request_throttles()
        response = session_client.patch(
            url, {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD}, format="json"
        )
        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        create_user.refresh_from_db()
        assert create_user.email != NEW_EMAIL

    @pytest.mark.django_db
    def test_guess_budget_is_not_shared_between_accounts(self, session_client, create_user, mock_email_tasks):
        """Wrong codes entered by one account do not count against another account's change to the same address."""
        other_client = APIClient()
        other_client.force_authenticate(user=User.objects.create(username="other", email="other@plane.so"))
        _spend_guess_budget(other_client, mock_email_tasks)

        code = _generate_code(session_client, mock_email_tasks)
        response = session_client.patch(
            reverse("user-email-update"),
            {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.email == NEW_EMAIL

    @pytest.mark.django_db
    def test_guess_budget_covers_every_address(self, session_client, create_user, mock_email_tasks):
        """Moving on to another address does not give the account a new budget."""
        _spend_guess_budget(session_client, mock_email_tasks, email="first@plane.so")

        code = _generate_code(session_client, mock_email_tasks)
        response = session_client.patch(
            reverse("user-email-update"),
            {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD},
            format="json",
        )
        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        create_user.refresh_from_db()
        assert create_user.email != NEW_EMAIL


@pytest.mark.contract
class TestUserEmailChangeEndsSessions:
    """Changing the email signs the user out everywhere, not only in the session that made the change."""

    @pytest.mark.django_db
    def test_email_change_deletes_all_user_sessions(self, session_client, create_user, mock_email_tasks):
        expires = timezone.now() + timedelta(days=1)
        other_user = User.objects.create(email="bystander@plane.so", username="bystander")
        Session.objects.create(
            session_key="own-other-device", session_data="", expire_date=expires, user_id=str(create_user.id)
        )
        Session.objects.create(
            session_key="bystander-device", session_data="", expire_date=expires, user_id=str(other_user.id)
        )

        code = _generate_code(session_client, mock_email_tasks)
        response = session_client.patch(
            reverse("user-email-update"),
            {"email": NEW_EMAIL, "code": code, "current_password": PASSWORD},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert not Session.objects.filter(user_id=str(create_user.id)).exists()
        assert Session.objects.filter(session_key="bystander-device").exists()
