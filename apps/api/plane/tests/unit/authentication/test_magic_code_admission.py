# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A client that has spent its own magic-code budget must not use up the shared one."""

from contextlib import suppress
from unittest import mock

import pytest

from plane.authentication.adapter.credential import CredentialAdapter
from plane.authentication.adapter.error import AuthenticationException
from plane.authentication.provider.credentials.magic_code import MagicCodeProvider
from plane.settings.redis import redis_instance

EMAIL = "owner-admission@plane.so"


@pytest.fixture(autouse=True)
def _clean_redis():
    ri = redis_instance()
    for key in ri.scan_iter(f"*magic_{EMAIL}*"):
        ri.delete(key)
    yield
    for key in ri.scan_iter(f"*magic_{EMAIL}*"):
        ri.delete(key)


def provider(ip, code=None):
    instance = object.__new__(MagicCodeProvider)
    instance.key = EMAIL if code is None else f"magic_{EMAIL}"
    instance.code = code
    instance._client_ip = lambda: ip
    return instance


@pytest.mark.unit
@pytest.mark.django_db
class TestMagicCodeAdmission:
    def test_exhausted_ip_does_not_consume_the_email_wide_issue_budget(self):
        attacker = provider("10.0.0.1")
        for _ in range(MagicCodeProvider.MAX_CODES_PER_WINDOW):
            attacker.initiate()
        for _ in range(MagicCodeProvider.MAX_CODES_PER_WINDOW_TOTAL * 2):
            with pytest.raises(AuthenticationException):
                attacker.initiate()

        provider("10.0.0.2").initiate()  # the owner, from another address, is still admitted

    def test_email_wide_issue_budget_blocks_many_admitted_clients(self):
        for i in range(MagicCodeProvider.MAX_CODES_PER_WINDOW_TOTAL):
            provider(f"10.0.1.{i}").initiate()
        with pytest.raises(AuthenticationException):
            provider("10.0.2.1").initiate()

    def test_exhausted_ip_does_not_consume_the_email_wide_verify_budget(self):
        key, token = provider("10.0.0.2").initiate()
        attacker = provider("10.0.0.1", code="00000000")
        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS_TOTAL * 2):
            with pytest.raises(AuthenticationException):
                attacker.set_user_data()

        owner = provider("10.0.0.2", code=token)
        with mock.patch.object(CredentialAdapter, "set_user_data") as accepted:
            owner.set_user_data()
        assert accepted.called

    def test_only_the_code_itself_is_stored_under_the_code_prefix(self):
        key, _ = provider("10.0.0.2").initiate()
        with pytest.raises(AuthenticationException):
            provider("10.0.0.2", code="00000000").set_user_data()

        ri = redis_instance()
        assert len(list(ri.scan_iter(f"*{key}*"))) > 1  # the counters were kept
        assert list(ri.scan_iter(f"magic_*{EMAIL}*")) == [key.encode()]

    @pytest.mark.parametrize("wrong_codes", [0, MagicCodeProvider.MAX_VERIFY_ATTEMPTS_TOTAL + 1])
    @pytest.mark.parametrize("record", ["3", "not json", "[]", "{}"])
    def test_unreadable_record_is_reported_as_expired(self, record, wrong_codes):
        key = f"magic_{EMAIL}"
        redis_instance().set(key, record, ex=600)
        redis_instance().set(MagicCodeProvider._verify_attempts_key(key), wrong_codes, ex=600)
        with pytest.raises(AuthenticationException) as error:
            provider("10.0.0.2", code="12345678").set_user_data()
        assert error.value.error_message == "EXPIRED_MAGIC_CODE_SIGN_UP"

    def test_codes_get_longer_after_repeated_wrong_codes(self):
        """Wrong codes are remembered across issued codes, and never stop the owner from signing in."""
        for issued in range(2):
            _, token = provider("10.0.0.2").initiate()
            assert len(token) == 8
            for i in range(10):
                with pytest.raises(AuthenticationException):
                    provider(f"10.0.3.{issued * 10 + i}", code="00000000").set_user_data()

        _, token = provider("10.0.0.2").initiate()
        assert len(token) == 12

        owner = provider("10.0.0.2", code=token)
        with mock.patch.object(CredentialAdapter, "set_user_data") as accepted:
            owner.set_user_data()
        assert accepted.called

    def _spend_wrong_codes(self, count):
        """Enter wrong codes, one per client, so no client reaches its own limit."""
        for i in range(count):
            with pytest.raises(AuthenticationException):
                provider(f"10.0.4.{i}", code="00000000").set_user_data()

    def _accepts(self, token):
        owner = provider("10.0.0.2", code=token)
        with mock.patch.object(CredentialAdapter, "set_user_data") as accepted, suppress(AuthenticationException):
            owner.set_user_data()
        return accepted.called

    def _accepts_while(self, token, meanwhile):
        """Check a code while ``meanwhile`` runs, right after the stored code was read."""
        read_record, pending = MagicCodeProvider._read_record, [meanwhile]

        def read(raw):
            if pending:
                pending.pop()()
            return read_record(raw)

        with mock.patch.object(MagicCodeProvider, "_read_record", staticmethod(read)):
            return self._accepts(token)

    def test_wrong_codes_do_not_cancel_a_long_code(self):
        redis_instance().set(MagicCodeProvider._wrong_codes_key(f"magic_{EMAIL}"), 20, ex=600)
        _, token = provider("10.0.0.2").initiate()
        assert len(token) == 12

        self._spend_wrong_codes(MagicCodeProvider.MAX_VERIFY_ATTEMPTS_TOTAL * 4)
        assert self._accepts(token)

    def test_one_client_still_has_a_limit_on_a_long_code(self):
        redis_instance().set(MagicCodeProvider._wrong_codes_key(f"magic_{EMAIL}"), 20, ex=600)
        _, token = provider("10.0.0.2").initiate()

        for _ in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            with pytest.raises(AuthenticationException):
                provider("10.0.0.2", code="00000000").set_user_data()
        assert not self._accepts(token)

    def test_wrong_codes_cancel_a_short_code(self):
        """The length of the stored code decides, not the wrong codes counted since it was issued."""
        _, token = provider("10.0.0.2").initiate()
        assert len(token) == 8

        self._spend_wrong_codes(MagicCodeProvider.MAX_VERIFY_ATTEMPTS_TOTAL)
        assert not self._accepts(token)

    def test_cancelling_a_short_code_keeps_the_code_that_replaced_it(self):
        """The owner requests a new code while the last allowed wrong code for the old one is checked."""
        provider("10.0.0.2").initiate()
        self._spend_wrong_codes(MagicCodeProvider.MAX_VERIFY_ATTEMPTS_TOTAL - 1)
        issued = []
        self._accepts_while("00000000", lambda: issued.append(provider("10.0.0.2").initiate()[1]))
        assert len(issued[0]) == 12
        assert self._accepts(issued[0])

    def test_accepting_a_code_keeps_the_code_that_replaced_it(self):
        """The owner requests a new code while the right old one is checked: only the new one counts."""
        _, token = provider("10.0.0.2").initiate()
        issued = []
        accepted = self._accepts_while(token, lambda: issued.append(provider("10.0.0.2").initiate()[1]))
        assert self._accepts(issued[0])
        assert not accepted

    def test_code_sent_twice_at_the_same_time_is_accepted_once(self):
        _, token = provider("10.0.0.2").initiate()
        first = []
        second = self._accepts_while(token, lambda: first.append(self._accepts(token)))
        assert (first, second) == ([True], False)
