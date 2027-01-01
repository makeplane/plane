# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""An email change is confirmed from the new address and from the account as it is today.

A verified account confirms with a second code sent to its current address. An account whose address
was never verified confirms with its password, or with the second code when it has no password.
"""

from io import StringIO
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.app.serializers import UserMeSerializer
from plane.app.views.user.base import UserEndpoint
from plane.authentication.provider.credentials.magic_code import MagicCodeProvider
from plane.bgtasks.user_email_update_task import send_email_update_magic_code
from plane.db.models import APIToken, Profile, Session, User
from plane.license.models import Instance, InstanceAdmin

NEW_EMAIL = "changed@plane.so"
OTHER_EMAIL = "another@plane.so"
PASSWORD = "test-password"
STRONG_PASSWORD = "Chosen-in-session-456!"
CODES_PER_ACCOUNT = 5
GUESSES_PER_ACCOUNT = 20


def _clear(*prefixes):
    for prefix in prefixes:
        cache.delete_pattern(f"{prefix}*")


@pytest.fixture(autouse=True)
def _clean_cache():
    _clear("throttle_", "email_update_", "magic_email_update_")
    yield
    _clear("throttle_", "email_update_", "magic_email_update_")


@pytest.fixture
def send_code():
    with (
        patch("plane.app.views.user.base.send_email_update_magic_code.delay") as send_code,
        patch("plane.app.views.user.base.send_email_update_confirmation.delay"),
    ):
        yield send_code


@pytest.fixture
def verified_user(create_user):
    create_user.is_email_verified = True
    create_user.save()
    return create_user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _request_codes(client, send_code, email=NEW_EMAIL):
    """Request a change; returns the response and the codes sent, by recipient."""
    _clear("throttle_")
    send_code.reset_mock()
    response = client.post(reverse("user-email-verify-code"), {"email": email}, format="json")
    return response, {call.args[0]: call.args[1] for call in send_code.call_args_list}


def _change(client, email=NEW_EMAIL, **confirmation):
    _clear("throttle_")
    return client.patch(reverse("user-email-update"), {"email": email, **confirmation}, format="json")


def _wrong(code):
    return "10000000" if code != "10000000" else "10000001"


def _assert_refused(response, user, field, reason, status_code=status.HTTP_400_BAD_REQUEST):
    assert response.status_code == status_code
    assert (response.data["field"], response.data["reason"]) == (field, reason)
    assert User.objects.get(pk=user.pk).email == user.email != NEW_EMAIL


@pytest.mark.contract
@pytest.mark.django_db
class TestVerifiedAccountConfirmsFromCurrentAddress:
    def test_each_address_gets_its_own_code(self, session_client, verified_user, send_code):
        response, codes = _request_codes(session_client, send_code)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["confirm_with"] == "code"
        assert set(codes) == {NEW_EMAIL, verified_user.email}
        assert codes[NEW_EMAIL] != codes[verified_user.email]
        # Only the mail to the current address names the address the account would move to
        assert [call.args[2:] for call in send_code.call_args_list] == [(), (NEW_EMAIL,)]

    def test_both_codes_change_the_email_and_end_sessions(self, session_client, verified_user, send_code):
        Session.objects.create(
            session_key="own-other-device", session_data="", expire_date=timezone.now(), user_id=str(verified_user.id)
        )
        old_email = verified_user.email
        # Set on sign-in; from then on every save rotates the token
        verified_user.token_updated_at = timezone.now()
        verified_user.save()
        old_token, signed_in_at = verified_user.token, verified_user.token_updated_at
        api_token = APIToken.objects.create(user=verified_user)
        _, codes = _request_codes(session_client, send_code)

        response = _change(session_client, code=codes[NEW_EMAIL], current_email_code=codes[old_email])

        assert response.status_code == status.HTTP_200_OK
        verified_user.refresh_from_db()
        assert response.data == UserMeSerializer(verified_user).data
        assert verified_user.token != old_token
        assert verified_user.token_updated_at > signed_in_at
        assert (verified_user.email, verified_user.is_email_verified) == (NEW_EMAIL, True)
        assert not Session.objects.filter(user_id=str(verified_user.id)).exists()
        api_token.refresh_from_db()
        assert api_token.is_active

    def test_code_from_the_new_address_is_not_enough(self, session_client, verified_user, send_code):
        _, codes = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes[NEW_EMAIL])
        _assert_refused(response, verified_user, "current_email_code", "required")

    def test_password_does_not_replace_the_code(self, session_client, verified_user, send_code):
        _, codes = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes[NEW_EMAIL], current_password=PASSWORD)
        _assert_refused(response, verified_user, "current_email_code", "required")

    def test_errors_name_the_code_that_is_wrong(self, session_client, verified_user, send_code):
        _, codes = _request_codes(session_client, send_code)
        new_code, current_code = codes[NEW_EMAIL], codes[verified_user.email]

        response = _change(session_client, code=_wrong(new_code), current_email_code=current_code)
        _assert_refused(response, verified_user, "code", "invalid")
        response = _change(session_client, code=new_code, current_email_code=_wrong(current_code))
        _assert_refused(response, verified_user, "current_email_code", "invalid")
        # A wrong code in one field leaves both codes usable
        response = _change(session_client, code=new_code, current_email_code=current_code)
        assert response.status_code == status.HTTP_200_OK

    def test_current_address_code_ends_after_max_wrong_attempts(self, session_client, verified_user, send_code):
        _, codes = _request_codes(session_client, send_code)
        new_code, current_code = codes[NEW_EMAIL], codes[verified_user.email]
        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            _change(session_client, code=new_code, current_email_code=_wrong(current_code))

        # Keep the other code alive, so only the current address's own attempts decide the answer
        cache.delete(f"magic_email_update_{verified_user.id}_{NEW_EMAIL}:verify_attempts")
        response = _change(session_client, code=new_code, current_email_code=current_code)
        _assert_refused(response, verified_user, "current_email_code", "expired")

    def test_codes_work_once(self, session_client, verified_user, send_code):
        old_email = verified_user.email
        _, codes = _request_codes(session_client, send_code)
        confirmation = {"code": codes[NEW_EMAIL], "current_email_code": codes[old_email]}
        assert _change(session_client, **confirmation).status_code == status.HTTP_200_OK

        verified_user.email = old_email
        verified_user.save()
        _assert_refused(_change(session_client, **confirmation), verified_user, "code", "expired")
        # The second code is gone as well, not only the first one
        _, codes_again = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes_again[NEW_EMAIL], current_email_code=codes[old_email])
        _assert_refused(response, verified_user, "current_email_code", "invalid")

    def test_missing_code_is_logged_without_the_addresses(self, session_client, verified_user, send_code):
        _, codes = _request_codes(session_client, send_code)
        _clear("magic_email_update_current_")
        with patch("plane.app.views.user.base.logger") as logger:
            response = _change(session_client, code=codes[NEW_EMAIL], current_email_code="10000000")
        _assert_refused(response, verified_user, "current_email_code", "expired")
        logged = str(logger.warning.call_args)
        assert str(verified_user.id) in logged
        assert NEW_EMAIL not in logged
        assert verified_user.email not in logged

    def test_code_is_bound_to_the_new_address(self, session_client, verified_user, send_code):
        _, other_codes = _request_codes(session_client, send_code, email=OTHER_EMAIL)
        _, codes = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes[NEW_EMAIL], current_email_code=other_codes[verified_user.email])
        _assert_refused(response, verified_user, "current_email_code", "invalid")

    def test_code_is_bound_to_the_user(self, session_client, verified_user, send_code):
        other = User.objects.create(username="other", email="other@plane.so", is_email_verified=True)
        _, other_codes = _request_codes(_client(other), send_code)
        _, codes = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes[NEW_EMAIL], current_email_code=other_codes[other.email])
        _assert_refused(response, verified_user, "current_email_code", "invalid")

    def test_code_is_bound_to_the_address_it_was_sent_to(self, session_client, verified_user, send_code):
        """A code sent to an address the account has left since then does not confirm another change."""
        _, codes = _request_codes(session_client, send_code)
        current_code = codes[verified_user.email]
        verified_user.email = OTHER_EMAIL
        verified_user.save()
        response = _change(session_client, code=codes[NEW_EMAIL], current_email_code=current_code)
        _assert_refused(response, verified_user, "current_email_code", "expired")


@pytest.mark.contract
@pytest.mark.django_db
class TestUnverifiedAccount:
    def test_confirms_with_its_password(self, session_client, create_user, send_code):
        response, codes = _request_codes(session_client, send_code)
        assert response.data["confirm_with"] == "password"
        assert set(codes) == {NEW_EMAIL}

        response = _change(session_client, code=codes[NEW_EMAIL])
        _assert_refused(response, create_user, "current_password", "required")
        response = _change(session_client, code=codes[NEW_EMAIL], current_password="not-the-password")
        _assert_refused(response, create_user, "current_password", "invalid")
        response = _change(session_client, code=codes[NEW_EMAIL], current_password=PASSWORD)
        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.email == NEW_EMAIL
        # The code mailed to the new address proves it
        assert create_user.is_email_verified is True

    def test_keeps_a_profile_change_saved_meanwhile(self, session_client, create_user, send_code):
        _, codes = _request_codes(session_client, send_code)
        check_password = UserEndpoint._check_password

        def confirm_then_profile_changes(view, user, *args):
            error = check_password(view, user, *args)
            User.objects.filter(pk=user.pk).update(first_name="Renamed")
            return error

        with patch.object(UserEndpoint, "_check_password", confirm_then_profile_changes):
            response = _change(session_client, code=codes[NEW_EMAIL], current_password=PASSWORD)

        assert response.status_code == status.HTTP_200_OK
        account = User.objects.get(pk=create_user.pk)
        assert (account.email, account.is_email_verified) == (NEW_EMAIL, True)
        assert account.first_name == "Renamed"

    @pytest.mark.parametrize("admin", [None, "setup", "added"])
    def test_first_proof_ends_earlier_api_tokens(self, verified_user, send_code, admin):
        """As on a first code or OAuth sign-in, which also leaves the setup admin alone."""
        api_token = APIToken.objects.create(user=verified_user)
        if admin:
            instance = Instance.objects.create(
                instance_name="Test", instance_id="test", current_version="1.0.0", last_checked_at=timezone.now()
            )
            InstanceAdmin.objects.create(user=verified_user, instance=instance, is_setup_admin=admin == "setup")
        call_command("change_email", verified_user.email, OTHER_EMAIL)
        verified_user.refresh_from_db()
        client = _client(verified_user)

        _, codes = _request_codes(client, send_code)
        response = _change(client, code=codes[NEW_EMAIL], current_password=PASSWORD)

        assert response.status_code == status.HTTP_200_OK
        verified_user.refresh_from_db()
        api_token.refresh_from_db()
        assert (verified_user.email, verified_user.is_email_verified) == (NEW_EMAIL, True)
        assert verified_user.check_password(PASSWORD)
        assert api_token.is_active is (admin == "setup")

    @pytest.mark.parametrize("meanwhile", ["operator_changes_email", "password_changes"])
    def test_refused_if_the_account_changed_since_it_was_confirmed(
        self, session_client, create_user, send_code, meanwhile
    ):
        _, codes = _request_codes(session_client, send_code)
        check_password = UserEndpoint._check_password

        def confirm_then_account_changes(view, user, *args):
            error = check_password(view, user, *args)
            if meanwhile == "operator_changes_email":
                call_command("change_email", user.email, OTHER_EMAIL)
            else:
                account = User.objects.get(pk=user.pk)
                account.set_password(STRONG_PASSWORD)
                account.save()
            return error

        with patch.object(UserEndpoint, "_check_password", confirm_then_account_changes):
            response = _change(session_client, code=codes[NEW_EMAIL], current_password=PASSWORD)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert (response.data["field"], response.data["reason"]) == ("code", "expired")
        account = User.objects.get(pk=create_user.pk)
        if meanwhile == "operator_changes_email":
            assert account.email == OTHER_EMAIL
        else:
            assert account.email == create_user.email
            assert account.check_password(STRONG_PASSWORD)

    @pytest.fixture
    def passwordless_user(self, create_user):
        create_user.is_password_autoset = True
        create_user.save()
        return create_user

    def test_without_a_password_confirms_with_the_code(self, session_client, passwordless_user, send_code):
        response, codes = _request_codes(session_client, send_code)
        assert response.data["confirm_with"] == "code"
        assert set(codes) == {NEW_EMAIL, passwordless_user.email}
        response = _change(session_client, code=codes[NEW_EMAIL], current_password=PASSWORD)
        _assert_refused(response, passwordless_user, "current_email_code", "required")

    @pytest.mark.parametrize(
        "url,field", [("/auth/set-password/", "password"), ("/auth/change-password/", "new_password")]
    )
    def test_still_confirms_with_the_code_after_setting_a_password(
        self, session_client, passwordless_user, send_code, url, field
    ):
        response = session_client.post(url, {field: STRONG_PASSWORD}, format="json")
        assert response.status_code == status.HTTP_200_OK
        passwordless_user.refresh_from_db()
        assert passwordless_user.check_password(STRONG_PASSWORD)

        response, codes = _request_codes(session_client, send_code)
        assert response.data["confirm_with"] == "code"
        response = _change(session_client, code=codes[NEW_EMAIL], current_password=STRONG_PASSWORD)
        _assert_refused(response, passwordless_user, "current_email_code", "required")

    @pytest.mark.parametrize("during", ["authentication", "validation"])
    @pytest.mark.parametrize(
        "url,field", [("/auth/set-password/", "password"), ("/auth/change-password/", "new_password")]
    )
    def test_setting_a_password_leaves_an_email_changed_meanwhile_alone(self, passwordless_user, url, field, during):
        # The client keeps the account as it was when the request was authenticated
        client, old_password = _client(passwordless_user), passwordless_user.password

        def operator_changes_email(*_args):
            call_command("change_email", passwordless_user.email, OTHER_EMAIL)
            return True

        if during == "authentication":
            operator_changes_email()
            response = client.post(url, {field: STRONG_PASSWORD}, format="json")
        else:
            with patch("plane.authentication.views.common.is_password_strong", operator_changes_email):
                response = client.post(url, {field: STRONG_PASSWORD}, format="json")

        account = User.objects.get(pk=passwordless_user.pk)
        assert (account.email, account.is_email_verified) == (OTHER_EMAIL, False)
        assert account.password == old_password
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    @pytest.mark.parametrize("during", ["authentication", "validation"])
    @pytest.mark.parametrize(
        "url,autoset,body",
        [
            ("/auth/set-password/", True, {"password": STRONG_PASSWORD}),
            ("/auth/change-password/", False, {"old_password": PASSWORD, "new_password": STRONG_PASSWORD}),
        ],
    )
    def test_setting_a_password_leaves_one_changed_meanwhile_alone(self, create_user, url, autoset, body, during):
        create_user.is_password_autoset = autoset
        create_user.save()
        client = _client(create_user)

        def mailbox_sign_in_replaces_password(*_args):
            account = User.objects.get(pk=create_user.pk)
            account.set_password("replaced-meanwhile")
            account.is_password_autoset = account.is_email_verified = True
            account.save()
            return True

        if during == "authentication":
            mailbox_sign_in_replaces_password()
            response = client.post(url, body, format="json")
        else:
            with patch("plane.authentication.views.common.is_password_strong", mailbox_sign_in_replaces_password):
                response = client.post(url, body, format="json")

        account = User.objects.get(pk=create_user.pk)
        assert account.check_password("replaced-meanwhile")
        assert account.is_password_autoset is True
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    @patch("plane.app.views.user.base.user_deactivation_email.delay")
    def test_deactivation_leaves_no_session_to_set_a_password_from(self, _mail, create_user):
        """Deactivation clears the password too, so a later session has to come from a new sign-in."""
        Profile.objects.get_or_create(user=create_user)
        here, elsewhere = APIClient(), APIClient()
        here.force_login(create_user)
        elsewhere.force_login(create_user)
        assert elsewhere.get("/api/users/me/").status_code == status.HTTP_200_OK

        response = here.delete("/api/users/me/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        call_command("activate_user", create_user.email)

        for client in (here, elsewhere):
            response = client.post("/auth/set-password/", {"password": STRONG_PASSWORD}, format="json")
            assert response.status_code == status.HTTP_401_UNAUTHORIZED
        create_user.refresh_from_db()
        assert create_user.is_password_autoset is True
        assert create_user.is_email_verified is False

    def test_changing_a_password_does_not_verify_the_address(self, session_client, create_user):
        response = session_client.post(
            "/auth/change-password/", {"old_password": PASSWORD, "new_password": STRONG_PASSWORD}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.is_email_verified is False


@pytest.mark.contract
@pytest.mark.django_db
class TestCurrentAddressLimits:
    """The second confirmation has its own limits, counted per account."""

    def test_guess_budget_is_per_account(self, session_client, verified_user, send_code):
        cache.set(f"email_update_current_guesses:{verified_user.id}", GUESSES_PER_ACCOUNT, timeout=60)
        _, codes = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes[NEW_EMAIL], current_email_code=codes[verified_user.email])
        _assert_refused(
            response, verified_user, "current_email_code", "too_many_attempts", status.HTTP_429_TOO_MANY_REQUESTS
        )

        other = User.objects.create(username="other", email="other@plane.so", is_email_verified=True)
        _, codes = _request_codes(_client(other), send_code)
        response = _change(_client(other), code=codes[NEW_EMAIL], current_email_code=codes[other.email])
        assert response.status_code == status.HTTP_200_OK

    def test_password_guesses_are_limited_too(self, session_client, create_user, send_code):
        cache.set(f"email_update_current_guesses:{create_user.id}", GUESSES_PER_ACCOUNT, timeout=60)
        _, codes = _request_codes(session_client, send_code)
        response = _change(session_client, code=codes[NEW_EMAIL], current_password=PASSWORD)
        _assert_refused(
            response, create_user, "current_password", "too_many_attempts", status.HTTP_429_TOO_MANY_REQUESTS
        )

    def test_send_limit_is_per_account(self, session_client, verified_user, send_code):
        for index in range(CODES_PER_ACCOUNT):
            response, _ = _request_codes(session_client, send_code, email=f"target{index}@plane.so")
            assert response.status_code == status.HTTP_200_OK

        # Refused requests send nothing and leave the new address's shared count alone
        for _ in range(5):
            response, codes = _request_codes(session_client, send_code)
            assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
            assert codes == {}
        other = User.objects.create(username="other", email="other@plane.so", is_email_verified=True)
        response, codes = _request_codes(_client(other), send_code)
        assert response.status_code == status.HTTP_200_OK
        assert set(codes) == {NEW_EMAIL, other.email}


@pytest.mark.contract
@pytest.mark.django_db
class TestCodeMail:
    @pytest.fixture
    def outbox(self, monkeypatch):
        monkeypatch.setattr(
            "plane.bgtasks.user_email_update_task.get_email_configuration",
            lambda: ("smtp.invalid", "", "", "587", "0", "0", "team@plane.so"),
        )
        monkeypatch.setattr(
            "plane.bgtasks.user_email_update_task.get_connection",
            lambda **_: mail.get_connection("django.core.mail.backends.locmem.EmailBackend"),
        )
        mail.outbox = []
        return mail

    @pytest.fixture
    def queued_mail(self, session_client, verified_user, send_code):
        """The arguments of the queued mail to the current address."""
        _request_codes(session_client, send_code)
        (args,) = [call.args for call in send_code.call_args_list if call.args[0] == verified_user.email]
        return args

    def test_current_address_mail_names_the_change(self, outbox, queued_mail):
        email, code, new_email = queued_mail
        send_email_update_magic_code(*queued_mail)
        (message,) = outbox.outbox
        html = message.alternatives[0][0]
        assert message.to == [email]
        assert message.subject == "Confirm your email address change"
        assert code in html and new_email in html
        assert "login code" not in html and "sign-in page" not in html

    @pytest.mark.parametrize("superseded_by", ["operator", "new_request", "expiry"])
    def test_superseded_current_address_mail_is_not_sent(
        self, outbox, queued_mail, session_client, send_code, superseded_by
    ):
        if superseded_by == "operator":
            call_command("change_email", queued_mail[0], OTHER_EMAIL)
        elif superseded_by == "new_request":
            _request_codes(session_client, send_code)
        else:
            _clear("magic_email_update_current_")
        send_email_update_magic_code(*queued_mail)
        assert outbox.outbox == []

    def test_replaced_new_address_mail_is_not_sent(self, outbox, session_client, verified_user, send_code):
        _request_codes(session_client, send_code)
        (first,) = [call for call in send_code.call_args_list if call.args[0] == NEW_EMAIL]
        _request_codes(session_client, send_code)
        (second,) = [call for call in send_code.call_args_list if call.args[0] == NEW_EMAIL]

        send_email_update_magic_code(*first.args, **first.kwargs)
        assert outbox.outbox == []

        send_email_update_magic_code(*second.args, **second.kwargs)
        (message,) = outbox.outbox
        assert second.args[1] in message.alternatives[0][0]

    def test_new_address_mail_is_unchanged(self, outbox):
        send_email_update_magic_code(NEW_EMAIL, "12345678")
        (message,) = outbox.outbox
        assert message.to == [NEW_EMAIL]
        assert message.subject == "Verify your new email address"
        assert "Your login code for Plane" in message.alternatives[0][0]


@pytest.mark.contract
@pytest.mark.django_db
class TestChangeEmailCommand:
    """An operator can change the email of someone who lost the mailbox."""

    @pytest.mark.parametrize("verified", [True, False])
    def test_changes_the_email_and_ends_only_that_accounts_sessions(self, create_user, verified):
        create_user.is_email_verified = verified
        create_user.save()
        other = User.objects.create(username="other", email="other@plane.so")
        for key, user in (("own", create_user), ("bystander", other)):
            Session.objects.create(session_key=key, session_data="", expire_date=timezone.now(), user_id=str(user.id))

        output = StringIO()
        call_command("change_email", f" {create_user.email.upper()} ", "Changed@Plane.so", stdout=output)

        create_user.refresh_from_db()
        assert create_user.email == NEW_EMAIL
        # The command does not prove the new mailbox, whatever was known about the old one
        assert create_user.is_email_verified is False
        assert create_user.check_password(PASSWORD)
        assert list(Session.objects.values_list("session_key", flat=True)) == ["bystander"]
        # The password still works, so the operator is told how to end that as well
        assert f"reset_password {NEW_EMAIL}" in output.getvalue()

    @pytest.mark.parametrize(
        "current,new,message",
        [
            ("nobody@plane.so", NEW_EMAIL, "does not exist"),
            ("test@plane.so", "not-an-email", "not a valid email"),
            ("test@plane.so", "test@plane.so", "already"),
            ("test@plane.so", "other@plane.so", "already"),
        ],
    )
    def test_refuses_what_it_cannot_change(self, create_user, current, new, message):
        User.objects.create(username="other", email="other@plane.so")
        with pytest.raises(CommandError, match=message):
            call_command("change_email", current, new)
        create_user.refresh_from_db()
        assert create_user.email == "test@plane.so"
