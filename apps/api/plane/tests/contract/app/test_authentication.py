# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import uuid
import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from django.test import Client
from django.core.exceptions import ValidationError
from unittest.mock import patch

from plane.authentication.provider.credentials.magic_code import MagicCodeProvider
from plane.authentication.rate_limit import AuthenticationThrottle
from plane.authentication.utils.host import base_host
from plane.db.models import User
from plane.settings.redis import redis_instance
from plane.license.models import Instance


def _clear_auth_throttle_keys():
    """Delete only the AuthenticationThrottle history keys from the shared cache.

    DRF's SimpleRateThrottle stores request history under
    ``throttle_<scope>_<ident>`` keys, so scoping the pattern to
    ``throttle_authentication_`` removes just this throttle's entries instead
    of wiping unrelated cache state.
    """
    cache.delete_pattern("throttle_authentication_*")


def _clear_magic_keys(ri, key):
    """Delete a magic code and every counter kept for it."""
    ri.delete(key, *ri.scan_iter(f"*{key}*"))


@pytest.fixture(autouse=True)
def _reset_auth_throttle_cache():
    """Clear the auth throttle state around every test in this module.

    The auth endpoints apply a per-IP throttle (AuthenticationThrottle) whose
    request history lives in the Django cache. Because the test session reuses a
    single cache, that count leaks across tests and trips RATE_LIMIT_EXCEEDED in
    classes that don't reset it. This mirrors the per-class ``_clear_state``
    fixtures already used by the throttle / verify-attempt classes, applied
    module-wide so every auth test starts from a clean throttle state.
    """
    _clear_auth_throttle_keys()
    yield
    _clear_auth_throttle_keys()


@pytest.fixture
def setup_instance(db):
    """Create and configure an instance for authentication tests"""
    instance_id = uuid.uuid4() if not Instance.objects.exists() else Instance.objects.first().id

    # Create or update instance with all required fields
    instance, _ = Instance.objects.update_or_create(
        id=instance_id,
        defaults={
            "instance_name": "Test Instance",
            "instance_id": str(uuid.uuid4()),
            "current_version": "1.0.0",
            "domain": "http://localhost:8000",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )
    return instance


@pytest.fixture
def django_client():
    """Return a Django test client with User-Agent header for handling redirects"""
    client = Client(HTTP_USER_AGENT="Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:15.0) Gecko/20100101 Firefox/15.0.1")
    return client


@pytest.mark.contract
class TestMagicLinkGenerate:
    """Test magic link generation functionality"""

    @pytest.fixture
    def setup_user(self, db):
        """Create a test user for magic link tests"""
        user = User.objects.create(email="user@plane.so")
        user.set_password("user@123")
        user.save()
        return user

    @pytest.mark.django_db
    def test_without_data(self, api_client, setup_user, setup_instance):
        """Test magic link generation with empty data"""
        url = reverse("magic-generate")
        try:
            response = api_client.post(url, {}, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST
        except ValidationError:
            # If a ValidationError is raised directly, that's also acceptable
            # as it indicates the empty email was rejected
            assert True

    @pytest.mark.django_db
    def test_email_validity(self, api_client, setup_user, setup_instance):
        """Test magic link generation with invalid email format"""
        url = reverse("magic-generate")
        try:
            response = api_client.post(url, {"email": "useremail.com"}, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert "error_code" in response.data  # Check for error code in response
        except ValidationError:
            # If a ValidationError is raised directly, that's also acceptable
            # as it indicates the invalid email was rejected
            assert True

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_magic_generate(self, mock_magic_link, api_client, setup_user, setup_instance):
        """Test successful magic link generation"""
        url = reverse("magic-generate")

        ri = redis_instance()
        _clear_magic_keys(ri, "magic_user@plane.so")

        response = api_client.post(url, {"email": "user@plane.so"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert "key" in response.data  # Check for key in response

        # Verify the mock was called with the expected arguments
        mock_magic_link.assert_called_once()
        args = mock_magic_link.call_args[0]
        assert args[0] == "user@plane.so"  # First arg should be the email

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_generated_code_is_eight_digits(self, mock_magic_link, api_client, setup_user, setup_instance):
        """The emailed sign-in code is an 8-digit number"""
        ri = redis_instance()
        _clear_magic_keys(ri, "magic_user@plane.so")

        response = api_client.post(reverse("magic-generate"), {"email": "user@plane.so"}, format="json")
        assert response.status_code == status.HTTP_200_OK

        code = mock_magic_link.call_args[0][2]
        assert len(code) == 8
        assert code.isdigit()

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_max_generate_attempt(self, mock_magic_link, api_client, setup_user, setup_instance):
        """Test exceeding maximum magic link generation attempts"""
        url = reverse("magic-generate")

        ri = redis_instance()
        _clear_magic_keys(ri, "magic_user@plane.so")

        for _ in range(4):
            api_client.post(url, {"email": "user@plane.so"}, format="json")

        response = api_client.post(url, {"email": "user@plane.so"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "error_code" in response.data  # Check for error code in response


@pytest.mark.contract
class TestSignInEndpoint:
    """Test sign-in functionality"""

    @pytest.fixture
    def setup_user(self, db):
        """Create a test user for authentication tests"""
        user = User.objects.create(email="user@plane.so")
        user.set_password("user@123")
        user.save()
        return user

    @pytest.mark.django_db
    def test_without_data(self, django_client, setup_user, setup_instance):
        """Test sign-in with empty data"""
        url = reverse("sign-in")
        response = django_client.post(url, {}, follow=True)

        # Check redirect contains error code
        assert "REQUIRED_EMAIL_PASSWORD_SIGN_IN" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    def test_email_validity(self, django_client, setup_user, setup_instance):
        """Test sign-in with invalid email format"""
        url = reverse("sign-in")
        response = django_client.post(url, {"email": "useremail.com", "password": "user@123"}, follow=True)

        # Check redirect contains error code
        assert "INVALID_EMAIL_SIGN_IN" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    def test_user_exists(self, django_client, setup_user, setup_instance):
        """Test sign-in with non-existent user"""
        url = reverse("sign-in")
        response = django_client.post(url, {"email": "user@email.so", "password": "user123"}, follow=True)

        # Check redirect contains error code
        assert "USER_DOES_NOT_EXIST" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    def test_password_validity(self, django_client, setup_user, setup_instance):
        """Test sign-in with incorrect password"""
        url = reverse("sign-in")
        response = django_client.post(url, {"email": "user@plane.so", "password": "user123"}, follow=True)

        # Check for the specific authentication error in the URL
        redirect_urls = [url for url, _ in response.redirect_chain]
        redirect_contents = " ".join(redirect_urls)

        # The actual error code for invalid password is AUTHENTICATION_FAILED_SIGN_IN
        assert "AUTHENTICATION_FAILED_SIGN_IN" in redirect_contents

    @pytest.mark.django_db
    def test_user_login(self, django_client, setup_user, setup_instance):
        """Test successful sign-in"""
        url = reverse("sign-in")

        # First make the request without following redirects
        response = django_client.post(url, {"email": "user@plane.so", "password": "user@123"}, follow=False)

        # Check that the initial response is a redirect (302) without error code
        assert response.status_code == 302
        assert "error_code" not in response.url

        # Now follow just the first redirect to avoid 404s
        response = django_client.get(response.url, follow=False)

        # The user should be authenticated regardless of the final page
        assert "_auth_user_id" in django_client.session

    @pytest.mark.django_db
    def test_password_sign_in_leaves_email_unverified(self, django_client, setup_user, setup_instance):
        """A password sign-in does not show control of the mailbox"""
        response = django_client.post(
            reverse("sign-in"), {"email": "user@plane.so", "password": "user@123"}, follow=False
        )

        assert "error_code" not in response.url
        setup_user.refresh_from_db()
        assert setup_user.is_email_verified is False

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("user_agent", "expected_user_agent"),
        [(None, ""), ("", ""), ("PlaneAuthTest/1.0", "PlaneAuthTest/1.0")],
        ids=["missing-header", "empty-header", "supplied-header"],
    )
    def test_sign_in_with_optional_user_agent(self, setup_user, setup_instance, user_agent, expected_user_agent):
        headers = {} if user_agent is None else {"HTTP_USER_AGENT": user_agent}
        client = Client(raise_request_exception=False, **headers)

        response = client.post(
            reverse("sign-in"),
            {"email": setup_user.email, "password": "user@123"},
        )

        assert response.status_code == status.HTTP_302_FOUND
        assert "error_code" not in response.url
        assert client.session["_auth_user_id"] == str(setup_user.id)
        setup_user.refresh_from_db()
        assert setup_user.last_login_uagent == expected_user_agent

    @pytest.mark.django_db
    def test_next_path_redirection(self, django_client, setup_user, setup_instance):
        """Test sign-in with next_path parameter"""
        url = reverse("sign-in")
        next_path = "workspaces"

        # First make the request without following redirects
        response = django_client.post(
            url,
            {"email": "user@plane.so", "password": "user@123", "next_path": next_path},
            follow=False,
        )

        # Check that the initial response is a redirect (302) without error code
        assert response.status_code == 302
        assert "error_code" not in response.url

        # In a real browser, the next_path would be used to build the absolute URL
        # Since we're just testing the authentication logic, we won't check for the exact URL structure
        # Instead, just verify that we're authenticated
        assert "_auth_user_id" in django_client.session


@pytest.mark.contract
class TestMagicSignIn:
    """Test magic link sign-in functionality"""

    @pytest.fixture
    def setup_user(self, db):
        """Create a test user for magic sign-in tests"""
        user = User.objects.create(email="user@plane.so")
        user.set_password("user@123")
        user.save()
        return user

    @pytest.mark.django_db
    def test_without_data(self, django_client, setup_user, setup_instance):
        """Test magic link sign-in with empty data"""
        url = reverse("magic-sign-in")
        response = django_client.post(url, {}, follow=True)

        # Check redirect contains error code
        assert "MAGIC_SIGN_IN_EMAIL_CODE_REQUIRED" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    def test_expired_invalid_magic_link(self, django_client, setup_user, setup_instance):
        """Test magic link sign-in with expired/invalid link"""
        ri = redis_instance()
        _clear_magic_keys(ri, "magic_user@plane.so")

        url = reverse("magic-sign-in")
        response = django_client.post(url, {"email": "user@plane.so", "code": "xxxx-xxxxx-xxxx"}, follow=False)

        # Check that we get a redirect
        assert response.status_code == 302

        # The actual error code is EXPIRED_MAGIC_CODE_SIGN_IN (when key doesn't exist)
        # or INVALID_MAGIC_CODE_SIGN_IN (when key exists but code doesn't match)
        assert "EXPIRED_MAGIC_CODE_SIGN_IN" in response.url or "INVALID_MAGIC_CODE_SIGN_IN" in response.url

    @pytest.mark.django_db
    def test_user_does_not_exist(self, django_client, setup_instance):
        """Test magic sign-in with non-existent user"""
        url = reverse("magic-sign-in")
        response = django_client.post(
            url,
            {"email": "nonexistent@plane.so", "code": "xxxx-xxxxx-xxxx"},
            follow=True,
        )

        # Check redirect contains error code
        assert "USER_DOES_NOT_EXIST" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_magic_code_sign_in(self, mock_magic_link, django_client, api_client, setup_user, setup_instance):
        """Test successful magic link sign-in process"""
        # First generate a magic link token
        gen_url = reverse("magic-generate")
        response = api_client.post(gen_url, {"email": "user@plane.so"}, format="json")

        # Check that the token generation was successful
        assert response.status_code == status.HTTP_200_OK

        # Since we're mocking the magic_link task, we need to manually get the token from Redis
        ri = redis_instance()
        user_data = json.loads(ri.get("magic_user@plane.so"))
        token = user_data["token"]

        # Use Django client to test the redirect flow without following redirects
        url = reverse("magic-sign-in")
        response = django_client.post(url, {"email": "user@plane.so", "code": token}, follow=False)

        # Check that the initial response is a redirect without error code
        assert response.status_code == 302
        assert "error_code" not in response.url

        # The user should now be authenticated
        assert "_auth_user_id" in django_client.session
        assert not ri.exists(MagicCodeProvider._issued_key("magic_user@plane.so"))

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_magic_code_sign_in_marks_email_verified(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """Signing in with the emailed code verifies an existing account's email"""
        ri = redis_instance()
        _clear_magic_keys(ri, "magic_user@plane.so")
        assert setup_user.is_email_verified is False

        api_client.post(reverse("magic-generate"), {"email": "user@plane.so"}, format="json")
        token = json.loads(ri.get("magic_user@plane.so"))["token"]
        response = django_client.post(reverse("magic-sign-in"), {"email": "user@plane.so", "code": token}, follow=False)

        assert "error_code" not in response.url
        setup_user.refresh_from_db()
        assert setup_user.is_email_verified is True

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_magic_sign_in_with_next_path(self, mock_magic_link, django_client, api_client, setup_user, setup_instance):
        """Test magic sign-in with next_path parameter"""
        # First generate a magic link token
        gen_url = reverse("magic-generate")
        response = api_client.post(gen_url, {"email": "user@plane.so"}, format="json")

        # Check that the token generation was successful
        assert response.status_code == status.HTTP_200_OK

        # Since we're mocking the magic_link task, we need to manually get the token from Redis
        ri = redis_instance()
        user_data = json.loads(ri.get("magic_user@plane.so"))
        token = user_data["token"]

        # Use Django client to test the redirect flow without following redirects.
        # next_path must start with "/" per validate_next_path (otherwise it's discarded).
        url = reverse("magic-sign-in")
        next_path = "/workspaces"
        response = django_client.post(
            url,
            {"email": "user@plane.so", "code": token, "next_path": next_path},
            follow=False,
        )

        # Check that the initial response is a redirect without error code
        assert response.status_code == 302
        assert "error_code" not in response.url

        # Check that the redirect URL contains the next_path (URL-encoded, leading slash → %2F)
        assert "workspaces" in response.url

        # The user should now be authenticated
        assert "_auth_user_id" in django_client.session


@pytest.mark.contract
class TestMagicSignUp:
    """Test magic link sign-up functionality"""

    @pytest.mark.django_db
    def test_without_data(self, django_client, setup_instance):
        """Test magic link sign-up with empty data"""
        url = reverse("magic-sign-up")
        response = django_client.post(url, {}, follow=True)

        # Check redirect contains error code
        assert "MAGIC_SIGN_UP_EMAIL_CODE_REQUIRED" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    def test_user_already_exists(self, django_client, db, setup_instance):
        """Test magic sign-up with existing user"""
        # Create a user that already exists
        User.objects.create(email="existing@plane.so")

        url = reverse("magic-sign-up")
        response = django_client.post(url, {"email": "existing@plane.so", "code": "xxxx-xxxxx-xxxx"}, follow=True)

        # Check redirect contains error code
        assert "USER_ALREADY_EXIST" in response.redirect_chain[-1][0]

    @pytest.mark.django_db
    def test_expired_invalid_magic_link(self, django_client, setup_instance):
        """Test magic link sign-up with expired/invalid link"""
        url = reverse("magic-sign-up")
        response = django_client.post(url, {"email": "new@plane.so", "code": "xxxx-xxxxx-xxxx"}, follow=False)

        # Check that we get a redirect
        assert response.status_code == 302

        # The actual error code is EXPIRED_MAGIC_CODE_SIGN_UP (when key doesn't exist)
        # or INVALID_MAGIC_CODE_SIGN_UP (when key exists but code doesn't match)
        assert "EXPIRED_MAGIC_CODE_SIGN_UP" in response.url or "INVALID_MAGIC_CODE_SIGN_UP" in response.url

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "route, error",
        [
            ("magic-sign-up", "INVALID_EMAIL_MAGIC_SIGN_UP"),
            ("space-magic-sign-up", "INVALID_EMAIL_MAGIC_SIGN_UP"),
            ("magic-sign-in", "INVALID_EMAIL_MAGIC_SIGN_IN"),
            ("space-magic-sign-in", "INVALID_EMAIL_MAGIC_SIGN_IN"),
        ],
    )
    def test_invalid_email_is_refused(self, django_client, setup_instance, route, error):
        """An address that is not a valid email is refused before any code is looked up"""
        response = django_client.post(reverse(route), {"email": "useremail.com", "code": "12345678"}, follow=False)

        assert response.status_code == 302
        assert error in response.url
        assert "email=useremail.com" in response.url

    @pytest.mark.django_db
    @pytest.mark.parametrize("route", ["magic-sign-in", "space-magic-sign-in"])
    def test_valid_email_without_an_account_is_still_reported(self, django_client, setup_instance, route):
        response = django_client.post(reverse(route), {"email": "nobody@plane.so", "code": "12345678"}, follow=False)
        assert "USER_DOES_NOT_EXIST" in response.url

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_magic_code_sign_up(self, mock_magic_link, django_client, api_client, setup_instance):
        """Test successful magic link sign-up process"""
        email = "newuser@plane.so"

        # First generate a magic link token
        gen_url = reverse("magic-generate")
        response = api_client.post(gen_url, {"email": email}, format="json")

        # Check that the token generation was successful
        assert response.status_code == status.HTTP_200_OK

        # Since we're mocking the magic_link task, we need to manually get the token from Redis
        ri = redis_instance()
        user_data = json.loads(ri.get(f"magic_{email}"))
        token = user_data["token"]

        # Use Django client to test the redirect flow without following redirects
        url = reverse("magic-sign-up")
        response = django_client.post(url, {"email": email, "code": token}, follow=False)

        # Check that the initial response is a redirect without error code
        assert response.status_code == 302
        assert "error_code" not in response.url

        # Check if user was created
        assert User.objects.filter(email=email).exists()

        # Check if user is authenticated
        assert "_auth_user_id" in django_client.session

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_magic_sign_up_with_next_path(self, mock_magic_link, django_client, api_client, setup_instance):
        """Test magic sign-up with next_path parameter"""
        email = "newuser2@plane.so"

        # First generate a magic link token
        gen_url = reverse("magic-generate")
        response = api_client.post(gen_url, {"email": email}, format="json")

        # Check that the token generation was successful
        assert response.status_code == status.HTTP_200_OK

        # Since we're mocking the magic_link task, we need to manually get the token from Redis
        ri = redis_instance()
        user_data = json.loads(ri.get(f"magic_{email}"))
        token = user_data["token"]

        # Use Django client to test the redirect flow without following redirects
        url = reverse("magic-sign-up")
        next_path = "onboarding"
        response = django_client.post(url, {"email": email, "code": token, "next_path": next_path}, follow=False)

        # Check that the initial response is a redirect without error code
        assert response.status_code == 302
        assert "error_code" not in response.url

        # In a real browser, the next_path would be used to build the absolute URL
        # Since we're just testing the authentication logic, we won't check for the exact URL structure

        # Check if user was created
        assert User.objects.filter(email=email).exists()

        # Check if user is authenticated
        assert "_auth_user_id" in django_client.session


def _generate_magic_token(api_client, email):
    """Hit /magic-generate/ for `email` and return the token that landed in Redis."""
    gen_url = reverse("magic-generate")
    response = api_client.post(gen_url, {"email": email}, format="json")
    assert response.status_code == status.HTTP_200_OK
    ri = redis_instance()
    return json.loads(ri.get(f"magic_{email}"))["token"]


@pytest.mark.contract
class TestMagicSignInVerifyAttempts:
    """Per-token wrong-code attempt counter and exhaustion behavior (GHSA-9pvm-fcf6-9234)."""

    EMAIL = "verify-attempts@plane.so"

    @pytest.fixture
    def setup_user(self, db):
        user = User.objects.create(email=self.EMAIL)
        user.set_password("user@123")
        user.save()
        return user

    @pytest.fixture(autouse=True)
    def _clear_state(self):
        """Reset throttle cache and magic-link redis state between tests in this class."""
        _clear_auth_throttle_keys()
        ri = redis_instance()
        _clear_magic_keys(ri, f"magic_{self.EMAIL}")
        yield
        _clear_auth_throttle_keys()
        _clear_magic_keys(ri, f"magic_{self.EMAIL}")

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_exhausted_after_max_wrong_attempts(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """
        After MAX_VERIFY_ATTEMPTS wrong codes the next verify must redirect with
        EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN for that client; the code itself stays
        valid for other clients.

        With MAX_VERIFY_ATTEMPTS=5 the 5th wrong attempt itself triggers exhaustion
        (4 INVALID + 1 EXHAUSTED).
        """
        _generate_magic_token(api_client, self.EMAIL)
        url = reverse("magic-sign-in")
        ri = redis_instance()

        # First (MAX-1) wrong attempts: each redirects with INVALID_MAGIC_CODE_SIGN_IN.
        for i in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 1):
            response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
            assert response.status_code == 302, f"attempt {i + 1} unexpected status"
            assert "INVALID_MAGIC_CODE_SIGN_IN" in response.url, f"attempt {i + 1} did not return INVALID"

        # Token and counter both still live, with counter at MAX-1.
        assert ri.exists(f"magic_{self.EMAIL}")
        attempts_key = MagicCodeProvider._verify_attempts_key(f"magic_{self.EMAIL}")
        assert int(ri.get(attempts_key)) == MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 1

        # The MAX-th wrong attempt is the exhausting one.
        response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
        assert response.status_code == 302
        assert "EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN" in response.url

        # The token survives; this client stays refused.
        assert ri.exists(f"magic_{self.EMAIL}")
        response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
        assert response.status_code == 302
        assert "EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN" in response.url

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_other_client_cannot_burn_the_code(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """Wrong codes from one client must not invalidate the emailed code for the owner."""
        token = _generate_magic_token(api_client, self.EMAIL)
        url = reverse("magic-sign-in")
        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            _clear_auth_throttle_keys()
            django_client.post(url, {"email": self.EMAIL, "code": "000000"}, REMOTE_ADDR="10.9.9.9", follow=False)

        _clear_auth_throttle_keys()
        response = django_client.post(url, {"email": self.EMAIL, "code": token}, REMOTE_ADDR="10.1.1.1", follow=False)
        assert response.status_code == 302
        assert "error_code" not in response.url
        assert "_auth_user_id" in django_client.session

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_other_client_cannot_exhaust_code_requests(
        self, mock_magic_link, api_client, setup_user, setup_instance
    ):
        """One client spending its issue cap must not stop the owner requesting a code."""
        url = reverse("magic-generate")
        for _ in range(MagicCodeProvider.MAX_CODES_PER_WINDOW):
            _clear_auth_throttle_keys()
            api_client.post(url, {"email": self.EMAIL}, format="json", REMOTE_ADDR="10.9.9.9")
        _clear_auth_throttle_keys()
        response = api_client.post(url, {"email": self.EMAIL}, format="json", REMOTE_ADDR="10.9.9.9")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        _clear_auth_throttle_keys()
        response = api_client.post(url, {"email": self.EMAIL}, format="json", REMOTE_ADDR="10.1.1.1")
        assert response.status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_correct_code_accepted_on_last_attempt(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """A correct code on the MAX-th attempt still signs in."""
        token = _generate_magic_token(api_client, self.EMAIL)
        url = reverse("magic-sign-in")

        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 1):
            django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)

        response = django_client.post(url, {"email": self.EMAIL, "code": token}, follow=False)
        assert response.status_code == 302
        assert "error_code" not in response.url
        assert "_auth_user_id" in django_client.session

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_correct_code_refused_once_attempts_spent(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """
        Every verify counts against the client's attempt budget before the code is
        compared, so a correct code is refused once that client spent its attempts.
        """
        token = _generate_magic_token(api_client, self.EMAIL)
        ri = redis_instance()
        ips_key = MagicCodeProvider._verify_ips_key(f"magic_{self.EMAIL}")
        ri.hset(ips_key, "127.0.0.1", MagicCodeProvider.MAX_VERIFY_ATTEMPTS)
        ri.expire(ips_key, 600)

        response = django_client.post(reverse("magic-sign-in"), {"email": self.EMAIL, "code": token}, follow=False)
        assert response.status_code == 302
        assert "EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN" in response.url
        assert "_auth_user_id" not in django_client.session

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_issued_code_limit_persists(self, mock_magic_link, django_client, api_client, setup_user, setup_instance):
        """Codes issued per email stay capped per window when earlier codes hit the verify cap."""
        url = reverse("magic-sign-in")
        gen_url = reverse("magic-generate")
        ri = redis_instance()
        issued_key = MagicCodeProvider._issued_key(f"magic_{self.EMAIL}")

        # The first code plus 3 regenerations are issued; the next request is refused.
        for request_number in range(4):
            # Stay under the per-IP throttle; this test is about the per-email cap.
            _clear_auth_throttle_keys()
            _generate_magic_token(api_client, self.EMAIL)
            for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
                response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
            assert "EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN" in response.url
            # The issue window is fixed: later requests must not extend its TTL.
            if request_number == 0:
                assert 0 < ri.ttl(issued_key) <= MagicCodeProvider.ISSUE_WINDOW_SECONDS
                ri.expire(issued_key, 60)
            else:
                assert 0 < ri.ttl(issued_key) <= 60

        _clear_auth_throttle_keys()
        response = api_client.post(gen_url, {"email": self.EMAIL}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_message"] == "EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN"

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_counter_increments_on_each_wrong_attempt(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """The verify_attempts counter increments by exactly one per wrong-code POST."""
        _generate_magic_token(api_client, self.EMAIL)
        url = reverse("magic-sign-in")
        ri = redis_instance()
        counter_key = MagicCodeProvider._verify_attempts_key(f"magic_{self.EMAIL}")

        # Before any wrong attempt the counter does not exist (Lua INCR creates it).
        assert not ri.exists(counter_key)

        for expected in range(1, MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
            assert int(ri.get(counter_key)) == expected, f"counter mismatch after {expected} attempts"

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_counter_resets_on_token_regeneration(
        self, mock_magic_link, django_client, api_client, setup_user, setup_instance
    ):
        """
        Regenerating the magic-link must reset the verify-attempt counter so the
        user isn't pre-locked-out by a previous session's wrong attempts.
        """
        _generate_magic_token(api_client, self.EMAIL)
        url = reverse("magic-sign-in")
        ri = redis_instance()
        counter_key = MagicCodeProvider._verify_attempts_key(f"magic_{self.EMAIL}")

        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 2):
            django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
        assert int(ri.get(counter_key)) == MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 2

        # Regenerate the magic-link — the counter should be cleared.
        _generate_magic_token(api_client, self.EMAIL)
        assert not ri.exists(counter_key)

        # Fresh wrong attempt now produces INVALID (not EXHAUSTED) and counter starts at 1.
        response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
        assert "INVALID_MAGIC_CODE_SIGN_IN" in response.url
        assert int(ri.get(counter_key)) == 1


@pytest.mark.contract
class TestMagicSignUpVerifyAttempts:
    """Sign-up flow gets the same per-token attempt cap (no existing User row)."""

    EMAIL = "signup-verify-attempts@plane.so"

    @pytest.fixture(autouse=True)
    def _clear_state(self):
        _clear_auth_throttle_keys()
        ri = redis_instance()
        _clear_magic_keys(ri, f"magic_{self.EMAIL}")
        yield
        _clear_auth_throttle_keys()
        _clear_magic_keys(ri, f"magic_{self.EMAIL}")

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_signup_exhausted_after_max_wrong_attempts(
        self, mock_magic_link, django_client, api_client, setup_instance
    ):
        """The MAX-th wrong code on the sign-up endpoint returns the SIGN_UP variant of EXHAUSTED."""
        _generate_magic_token(api_client, self.EMAIL)
        url = reverse("magic-sign-up")
        ri = redis_instance()

        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS - 1):
            response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
            assert "INVALID_MAGIC_CODE_SIGN_UP" in response.url

        response = django_client.post(url, {"email": self.EMAIL, "code": "000000"}, follow=False)
        assert "EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_UP" in response.url
        assert ri.exists(f"magic_{self.EMAIL}")


@pytest.mark.contract
class TestAuthenticationThrottle:
    """Per-IP throttle on the redirect-flow magic-link and password endpoints."""

    @pytest.fixture(autouse=True)
    def _clear_state(self):
        _clear_auth_throttle_keys()
        yield
        _clear_auth_throttle_keys()

    @pytest.mark.django_db
    def test_magic_sign_in_throttled(self, django_client, setup_instance):
        """Posting past the configured rate from one IP returns RATE_LIMIT_EXCEEDED."""
        url = reverse("magic-sign-in")
        # Drop the rate so the test doesn't have to fire 10+ requests.
        with patch.object(AuthenticationThrottle, "rate", "2/minute"):
            for _ in range(2):
                response = django_client.post(url, {"email": "throttle@plane.so", "code": "000000"}, follow=False)
                assert response.status_code == 302
                assert "RATE_LIMIT_EXCEEDED" not in response.url

            # The 3rd request from the same IP within the window trips the throttle.
            response = django_client.post(url, {"email": "throttle@plane.so", "code": "000000"}, follow=False)
            assert response.status_code == 302
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_magic_sign_up_throttled(self, django_client, setup_instance):
        """The sign-up sibling shares the same scope and trips on the same per-IP budget."""
        url = reverse("magic-sign-up")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(url, {"email": "throttle-up@plane.so", "code": "000000"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(url, {"email": "throttle-up@plane.so", "code": "000000"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_password_sign_in_throttled(self, django_client, setup_instance):
        """The password sign-in endpoint is throttled per IP on the same scope."""
        url = reverse("sign-in")
        with patch.object(AuthenticationThrottle, "rate", "2/minute"):
            for _ in range(2):
                response = django_client.post(
                    url, {"email": "throttle@plane.so", "password": "secret123"}, follow=False
                )
                assert response.status_code == 302
                assert "RATE_LIMIT_EXCEEDED" not in response.url

            # The 3rd request from the same IP within the window trips the throttle.
            response = django_client.post(url, {"email": "throttle@plane.so", "password": "secret123"}, follow=False)
            assert response.status_code == 302
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_password_sign_up_throttled(self, django_client, setup_instance):
        """The password sign-up endpoint trips on the same per-IP budget."""
        url = reverse("sign-up")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(url, {"email": "throttle-up@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(url, {"email": "throttle-up@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_space_password_sign_in_throttled(self, django_client, setup_instance):
        """The spaces password sign-in endpoint is throttled per IP."""
        url = reverse("space-sign-in")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(url, {"email": "throttle@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(url, {"email": "throttle@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_space_password_sign_up_throttled(self, django_client, setup_instance):
        """The spaces password sign-up endpoint trips on the same per-IP budget."""
        url = reverse("space-sign-up")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(url, {"email": "throttle-up@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(url, {"email": "throttle-up@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_password_sign_in_throttled_for_authenticated_session(self, django_client, create_user, setup_instance):
        """A signed-in session shares the same per-IP budget as anonymous callers."""
        django_client.force_login(create_user)
        url = reverse("sign-in")
        with patch.object(AuthenticationThrottle, "rate", "2/minute"):
            for _ in range(2):
                response = django_client.post(
                    url, {"email": "throttle@plane.so", "password": "secret123"}, follow=False
                )
                assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(url, {"email": "throttle@plane.so", "password": "secret123"}, follow=False)
            assert response.status_code == 302
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    def test_email_check_throttled_for_authenticated_session(self, session_client, setup_instance):
        """DRF auth endpoints (throttle_classes) also throttle signed-in callers per IP."""
        url = reverse("email-check")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = session_client.post(url, {"email": "throttle@plane.so"}, format="json")
            assert response.status_code != status.HTTP_429_TOO_MANY_REQUESTS

            response = session_client.post(url, {"email": "throttle@plane.so"}, format="json")
            assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    @pytest.mark.django_db
    def test_change_password_throttled(self, session_client, setup_instance):
        """Old-password checks on change-password share the per-IP budget for signed-in callers."""
        url = "/auth/change-password/"
        payload = {"old_password": "wrong-password", "new_password": "a-Much-Stronger-Pass-2024!"}
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = session_client.post(url, payload, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST

            response = session_client.post(url, payload, format="json")
            assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    @pytest.mark.django_db
    def test_spoofed_forwarded_for_shares_the_client_budget(self, django_client, setup_instance, settings):
        """A client-supplied X-Forwarded-For entry does not get its own budget: the
        throttle keys on the address the proxy appended (NUM_PROXIES defaults to 1)."""
        # Pin the default so a local NUM_PROXIES override in apps/api/.env cannot change the result.
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        url = reverse("sign-in")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(
                url,
                {"email": "throttle@plane.so", "password": "secret123"},
                HTTP_X_FORWARDED_FOR="198.51.100.1, 203.0.113.9",
                follow=False,
            )
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(
                url,
                {"email": "throttle@plane.so", "password": "secret123"},
                HTTP_X_FORWARDED_FOR="198.51.100.2, 203.0.113.9",
                follow=False,
            )
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.parametrize("path", ["/auth/reset-password/", "/auth/spaces/reset-password/"])
    def test_reset_password_throttled(self, django_client, setup_instance, path):
        """Reset-password POSTs share the per-IP budget, so reset tokens cannot be guessed at line rate."""
        url = f"{path}MQ/invalid-token/"
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(url, {"password": "a-Much-Stronger-Pass-2024!"}, follow=False)
            assert response.status_code == 302
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(url, {"password": "a-Much-Stronger-Pass-2024!"}, follow=False)
            assert response.status_code == 302
            assert "RATE_LIMIT_EXCEEDED" in response.url

    @pytest.mark.django_db
    @pytest.mark.parametrize("path", ["/api/instances/admins/sign-in/", "/api/instances/admins/sign-up/"])
    def test_instance_admin_auth_throttled(self, django_client, setup_instance, path):
        """Instance-admin sign-in / sign-up share the per-IP budget and redirect to the admin app."""
        admin_base = base_host(request=None, is_admin=True).rstrip("/")
        with patch.object(AuthenticationThrottle, "rate", "1/minute"):
            response = django_client.post(path, {"email": "throttle@plane.so", "password": "secret123"}, follow=False)
            assert "RATE_LIMIT_EXCEEDED" not in response.url

            response = django_client.post(path, {"email": "throttle@plane.so", "password": "secret123"}, follow=False)
            assert response.status_code == 302
            assert "RATE_LIMIT_EXCEEDED" in response.url
            assert response.url.startswith(admin_base)


@pytest.mark.contract
class TestBotUserLoginBlocked:
    """Bot service accounts (is_bot=True) must never authenticate through the
    interactive login flow.

    Bots are internal identities (e.g. the WORKSPACE_SEED bot) that act only via
    API tokens. Every interactive provider funnels through
    Adapter.complete_login_or_signup(), which rejects bots with
    BOT_USER_LOGIN_FORBIDDEN (5017). These are regression guards for that block.
    """

    BOT_EMAIL = "bot-login@plane.so"
    HUMAN_EMAIL = "human-login@plane.so"
    PASSWORD = "Str0ng-Pass!42"

    @pytest.fixture(autouse=True)
    def _clear_state(self):
        """Reset throttle cache and the bot's magic-link redis state around each test."""
        _clear_auth_throttle_keys()
        ri = redis_instance()
        _clear_magic_keys(ri, f"magic_{self.BOT_EMAIL}")
        yield
        _clear_auth_throttle_keys()
        _clear_magic_keys(ri, f"magic_{self.BOT_EMAIL}")

    @pytest.fixture
    def bot_user(self, db):
        """An active bot account with a known password so the credential check
        passes and execution reaches the login chokepoint."""
        user = User.objects.create(email=self.BOT_EMAIL, is_bot=True, is_active=True)
        user.set_password(self.PASSWORD)
        user.save()
        return user

    @pytest.fixture
    def human_user(self, db):
        """A normal (non-bot) account, identical apart from is_bot, as a control."""
        user = User.objects.create(email=self.HUMAN_EMAIL, is_active=True)
        user.set_password(self.PASSWORD)
        user.save()
        return user

    @pytest.mark.django_db
    def test_bot_password_sign_in_blocked(self, django_client, bot_user, setup_instance):
        """Password sign-in with a bot's *correct* credentials is still rejected:
        the block happens after credential verification, so no session is created."""
        url = reverse("sign-in")
        response = django_client.post(url, {"email": self.BOT_EMAIL, "password": self.PASSWORD}, follow=False)
        assert response.status_code == 302
        assert "BOT_USER_LOGIN_FORBIDDEN" in response.url
        # The block must prevent authentication.
        assert "_auth_user_id" not in django_client.session

    @pytest.mark.django_db
    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_bot_magic_sign_in_blocked(self, mock_magic_link, django_client, api_client, bot_user, setup_instance):
        """The same block applies via a second provider (magic code), proving the
        guard sits at the shared chokepoint rather than in one provider."""
        token = _generate_magic_token(api_client, self.BOT_EMAIL)
        url = reverse("magic-sign-in")
        response = django_client.post(url, {"email": self.BOT_EMAIL, "code": token}, follow=False)
        assert response.status_code == 302
        assert "BOT_USER_LOGIN_FORBIDDEN" in response.url
        assert "_auth_user_id" not in django_client.session

    @pytest.mark.django_db
    def test_human_password_sign_in_allowed(self, django_client, human_user, setup_instance):
        """Control: a normal user with the identical setup still signs in — the
        guard is scoped strictly to is_bot and does not regress human logins."""
        url = reverse("sign-in")
        response = django_client.post(url, {"email": self.HUMAN_EMAIL, "password": self.PASSWORD}, follow=False)
        assert response.status_code == 302
        assert "BOT_USER_LOGIN_FORBIDDEN" not in response.url
        assert "error_code" not in response.url
        assert "_auth_user_id" in django_client.session


@pytest.mark.contract
class TestBotUserAdminSignInBlocked:
    """A bot must not sign in to the instance-admin console either.

    InstanceAdminSignInEndpoint mints its own session via user_login() outside
    Adapter.complete_login_or_signup(), so it carries an independent is_bot
    guard that rejects bots with ADMIN_AUTHENTICATION_FAILED before the admin
    membership check. (Uses the literal path because license/urls.py reuses the
    name "instance-admin-sign-in" for both sign-in and sign-up.)
    """

    ADMIN_SIGN_IN_PATH = "/api/instances/admins/sign-in/"
    BOT_EMAIL = "admin-bot@plane.so"
    PASSWORD = "Str0ng-Pass!42"

    @pytest.fixture(autouse=True)
    def _clear_state(self):
        _clear_auth_throttle_keys()
        yield
        _clear_auth_throttle_keys()

    @pytest.fixture
    def bot_user(self, db):
        user = User.objects.create(email=self.BOT_EMAIL, is_bot=True, is_active=True)
        user.set_password(self.PASSWORD)
        user.save()
        return user

    @pytest.mark.django_db
    def test_bot_admin_sign_in_blocked(self, django_client, bot_user, setup_instance):
        """A bot is rejected at the admin sign-in endpoint and no session is created,
        even though it is active and the password is correct."""
        response = django_client.post(
            self.ADMIN_SIGN_IN_PATH,
            {"email": self.BOT_EMAIL, "password": self.PASSWORD},
            follow=False,
        )
        assert response.status_code == 302
        assert "ADMIN_AUTHENTICATION_FAILED" in response.url
        assert "_auth_user_id" not in django_client.session
