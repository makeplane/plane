# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""After 50 wrong passwords in a day, only a browser that signed in to the account before may use its password."""

import time
from contextlib import contextmanager
from itertools import count
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory
from django.utils import timezone
from rest_framework.test import APIClient

from plane.authentication.adapter.base import Adapter
from plane.authentication.utils.password_limit import finish_password_check, start_password_check
from plane.authentication.views.app.password_management import generate_password_token
from plane.db.models import Profile, User
from plane.license.models import Instance, InstanceAdmin
from plane.settings.redis import redis_instance

EMAIL = "owner-limit@plane.so"
PASSWORD = "Owner-pass-8842!"
NEW_PASSWORD = "Fresh-pass-5519!"
# What an email change and a deactivation leave on the account
CHANGED = {"email": "owner-moved@plane.so", "is_email_verified": False, "is_active": False}
LIMIT = 50
LIMITED = "PASSWORD_SIGN_IN_LIMITED"

APP = "/auth/sign-in/"
SPACE = "/auth/spaces/sign-in/"
ADMIN = "/api/instances/admins/sign-in/"

_addresses = count(1)


class Browser(Client):
    """A client with its own cookies, sending every request from a new address."""

    def post(self, path, data=None, **extra):
        n = next(_addresses)
        address = f"10.{n >> 16 & 255}.{n >> 8 & 255}.{n & 255}"
        return super().post(path, data, REMOTE_ADDR=address, HTTP_USER_AGENT="Mozilla/5.0", **extra)

    def sign_in(self, path, password=PASSWORD, email=EMAIL):
        """The error shown, or None when the sign-in went through."""
        query = parse_qs(urlparse(self.post(path, {"email": email, "password": password}).url).query)
        return query.get("error_message", [None])[0]


def enter_wrong_passwords(times, paths=(APP, SPACE), email=EMAIL):
    for i in range(times):
        Browser().sign_in(paths[i % len(paths)], password=f"wrong-{i}", email=email)


def count_keys():
    return list(redis_instance().scan_iter("*wrong_passwords:*"))


def end_window():
    redis_instance().delete(*count_keys())


def reset_password(user):
    uidb64, token = generate_password_token(user)
    Browser().post(f"/auth/reset-password/{uidb64}/{token}/", {"password": NEW_PASSWORD})


def change_account(user):
    User.objects.filter(pk=user.pk).update(**CHANGED)


@contextmanager
def meanwhile(owner, method, action):
    """Run ``action`` once, at the moment a sign-in calls ``owner.method``."""
    original, actions = getattr(owner, method), [action]

    def wrapper(self, *args, **kwargs):
        if actions:
            actions.pop()()
        return original(self, *args, **kwargs)

    with patch.object(owner, method, wrapper):
        yield


@pytest.fixture(autouse=True)
def _clean_cache():
    def clean():
        for pattern in ("throttle_authentication_*", "forgot_password_issued:*"):
            cache.delete_pattern(pattern)
        ri = redis_instance()
        for key in [*count_keys(), *ri.scan_iter("password_checks:*")]:
            ri.delete(key)

    clean()
    yield
    clean()


@pytest.fixture(autouse=True)
def _config(monkeypatch, settings):
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast, for the many attempts


@pytest.fixture
def owner(db):
    """An instance admin, so the same account can use all three sign-in pages."""
    instance = Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    user = User(email=EMAIL, username="owner-limit", is_active=True, is_email_verified=True)
    user.set_password(PASSWORD)
    user.is_password_autoset = False
    user.save()
    Profile.objects.create(user=user)
    InstanceAdmin.objects.create(user=user, instance=instance, role=20)
    return user


@pytest.mark.contract
class TestPasswordSignInLimit:
    @pytest.mark.parametrize("path", [APP, SPACE, ADMIN])
    def test_new_browser_cannot_use_the_password_after_the_limit(self, owner, path):
        enter_wrong_passwords(LIMIT - 1)
        assert Browser().sign_in(path) is None

        enter_wrong_passwords(1)
        assert Browser().sign_in(path) == LIMITED
        assert Browser().sign_in(path, password="wrong") == LIMITED  # same answer for a wrong password

    def test_wrong_passwords_on_the_admin_sign_in_count_too(self, owner):
        enter_wrong_passwords(LIMIT, paths=(ADMIN,))
        assert Browser().sign_in(APP) == LIMITED

    def test_right_passwords_do_not_count(self, owner):
        for _ in range(LIMIT + 1):
            assert Browser().sign_in(APP) is None

    def test_count_ends_a_day_after_the_first_wrong_password(self, owner):
        ri = redis_instance()
        enter_wrong_passwords(1)
        (key,) = count_keys()
        ri.expire(key, 100)
        enter_wrong_passwords(LIMIT)
        assert 0 < ri.ttl(key) <= 100
        assert Browser().sign_in(APP) == LIMITED

        end_window()
        enter_wrong_passwords(1)
        assert 86000 < ri.ttl(key) <= 86400

    @pytest.mark.parametrize("known_from", [APP, SPACE, ADMIN])
    def test_known_browser_keeps_the_password(self, owner, known_from):
        browser = Browser()
        assert browser.sign_in(known_from) is None
        enter_wrong_passwords(LIMIT)

        for path in (APP, SPACE, ADMIN):
            assert browser.sign_in(path) is None

    def test_browser_stays_known_after_signing_out(self, owner):
        browser = Browser()
        browser.sign_in(APP)
        browser.post("/auth/sign-out/")
        enter_wrong_passwords(LIMIT)
        assert browser.sign_in(APP) is None

    def test_browser_is_known_for_each_account_it_signed_in_to(self, owner):
        other = User(email="other-limit@plane.so", username="other-limit", is_password_autoset=False)
        other.set_password(PASSWORD)
        other.save()
        Profile.objects.create(user=other)
        stranger, shared = Browser(), Browser()
        stranger.sign_in(APP, email=other.email)
        shared.sign_in(APP)
        shared.sign_in(APP, email=other.email)
        enter_wrong_passwords(LIMIT)

        assert stranger.sign_in(APP) == LIMITED
        assert shared.sign_in(APP) is None

    @pytest.mark.parametrize("change", [lambda value: "x" + value[1:], lambda value: "", lambda value: "é.;,"])
    def test_altered_cookie_is_not_accepted(self, owner, change):
        browser = Browser()
        browser.sign_in(APP)
        value = browser.cookies["known-browser"].value
        enter_wrong_passwords(LIMIT)

        copy = Browser()
        copy.cookies["known-browser"] = value
        assert copy.sign_in(APP) is None
        copy = Browser()
        copy.cookies["known-browser"] = change(value)
        assert copy.sign_in(APP) == LIMITED

    def test_cookie_is_not_readable_by_scripts(self, owner):
        browser = Browser()
        browser.sign_in(APP)
        cookie = browser.cookies["known-browser"]
        assert cookie["httponly"]
        assert cookie["max-age"] == 365 * 86400

    def test_password_change_ends_known_browsers_and_starts_a_new_count(self, owner):
        phone, laptop = Browser(), APIClient(HTTP_USER_AGENT="Mozilla/5.0")
        phone.sign_in(APP)
        laptop.post(APP, {"email": EMAIL, "password": PASSWORD}, REMOTE_ADDR="10.200.0.1")
        enter_wrong_passwords(LIMIT)
        response = laptop.post(
            "/auth/change-password/",
            {"old_password": PASSWORD, "new_password": NEW_PASSWORD},
            format="json",
            REMOTE_ADDR="10.200.0.2",
        )
        assert response.status_code == 200
        assert Browser().sign_in(APP, password=NEW_PASSWORD) is None  # new count

        enter_wrong_passwords(LIMIT)
        assert phone.sign_in(APP, password=NEW_PASSWORD) == LIMITED
        browser = Browser()
        browser.cookies["known-browser"] = laptop.cookies["known-browser"].value
        assert browser.sign_in(APP, password=NEW_PASSWORD) is None


@pytest.mark.contract
class TestOverlappingSignIns:
    @pytest.mark.parametrize("path", [APP, SPACE, ADMIN])
    def test_right_passwords_leave_the_count_unchanged(self, owner, path):
        enter_wrong_passwords(LIMIT - 1)
        second = []
        with meanwhile(User, "check_password", lambda: second.append(Browser().sign_in(path))):
            assert Browser().sign_in(path) is None
        assert second == [LIMITED]  # the running check holds the last place

        assert Browser().sign_in(path) is None
        enter_wrong_passwords(1)
        assert Browser().sign_in(path) == LIMITED

    @pytest.mark.parametrize("path", [APP, SPACE, ADMIN])
    def test_right_password_leaves_the_next_window_unchanged(self, owner, path):
        def next_window():
            end_window()
            enter_wrong_passwords(1)

        enter_wrong_passwords(1)
        with meanwhile(User, "check_password", next_window):
            assert Browser().sign_in(path) is None

        enter_wrong_passwords(LIMIT - 2)
        assert Browser().sign_in(path) is None
        enter_wrong_passwords(1)
        assert Browser().sign_in(path) == LIMITED

    def test_checks_running_together_cannot_pass_the_limit(self, owner):
        request = RequestFactory().post(APP)
        checks = [start_password_check(request, owner, EMAIL) for _ in range(LIMIT + 10)]
        assert checks.count(None) == 10

        for check in checks[:LIMIT]:
            finish_password_check(check, wrong=True)
        assert Browser().sign_in(APP) == LIMITED

    def test_check_that_never_finished_is_not_counted(self, owner):
        enter_wrong_passwords(LIMIT - 1)
        with patch.object(User, "check_password", side_effect=RuntimeError), pytest.raises(RuntimeError):
            Browser().sign_in(APP)

        with patch("time.time", return_value=time.time() + 61):
            assert Browser().sign_in(APP) is None

    @pytest.mark.parametrize(
        "path, owner_class, method",
        [(ADMIN, User, "check_password"), (APP, Adapter, "check_sync_enabled"), (SPACE, Adapter, "check_sync_enabled")],
    )
    def test_password_reset_during_a_sign_in_is_kept(self, owner, path, owner_class, method):
        with meanwhile(owner_class, method, lambda: reset_password(owner)):
            Browser().sign_in(path)
        owner.refresh_from_db()
        assert owner.check_password(NEW_PASSWORD)

    def test_password_reset_during_a_profile_sync_is_kept(self, owner):
        """OAuth sign-ins can copy the name and avatar, which takes as long as the avatar download."""
        sync = patch.object(Adapter, "check_sync_enabled", return_value=True)
        with sync, meanwhile(Adapter, "download_and_upload_avatar", lambda: reset_password(owner)):
            Browser().sign_in(APP)
        owner.refresh_from_db()
        assert owner.check_password(NEW_PASSWORD)

    @pytest.mark.parametrize(
        "path, owner_class, method",
        [(ADMIN, User, "check_password"), (APP, Adapter, "check_sync_enabled"), (SPACE, Adapter, "check_sync_enabled")],
    )
    def test_account_changes_during_a_sign_in_are_kept(self, owner, path, owner_class, method):
        """The sign-in saves what it set itself, not the email, its proof or the status it read earlier."""
        with meanwhile(owner_class, method, lambda: change_account(owner)):
            Browser().sign_in(path)
        assert User.objects.filter(pk=owner.pk, **CHANGED).exists()

    def test_account_changes_during_a_profile_sync_are_kept(self, owner):
        sync = patch.object(Adapter, "check_sync_enabled", return_value=True)
        with sync, meanwhile(Adapter, "download_and_upload_avatar", lambda: change_account(owner)):
            Browser().sign_in(APP)
        assert User.objects.filter(pk=owner.pk, **CHANGED).exists()


@pytest.mark.contract
class TestThereIsAlwaysAWayIn:
    def test_no_limit_when_the_instance_cannot_send_email(self, owner, monkeypatch):
        monkeypatch.setenv("EMAIL_HOST", "")
        enter_wrong_passwords(LIMIT + 5)
        for path in (APP, SPACE, ADMIN):
            assert Browser().sign_in(path) is None

    @patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
    def test_email_code_makes_the_browser_known(self, magic_link, owner):
        enter_wrong_passwords(LIMIT)
        browser = Browser()
        assert browser.sign_in(APP) == LIMITED

        browser.post("/auth/magic-generate/", {"email": EMAIL})
        code = magic_link.call_args.args[2]
        response = browser.post("/auth/magic-sign-in/", {"email": EMAIL, "code": code})
        assert "error_code" not in response.url
        assert browser.sign_in(APP) is None

    @pytest.mark.parametrize("reset_path", ["/auth/reset-password", "/auth/spaces/reset-password"])
    def test_password_reset_works_with_email_codes_turned_off(self, owner, monkeypatch, reset_path):
        monkeypatch.setenv("ENABLE_MAGIC_LINK_LOGIN", "0")
        enter_wrong_passwords(LIMIT)
        browser = Browser()
        assert browser.sign_in(APP) == LIMITED

        uidb64, token = generate_password_token(owner)
        response = browser.post(f"{reset_path}/{uidb64}/{token}/", {"password": NEW_PASSWORD})
        assert "error_code" not in response.url
        # Even when the new password reaches the limit before the owner signs in
        enter_wrong_passwords(LIMIT)
        for path in (APP, SPACE, ADMIN):
            assert browser.sign_in(path, password=NEW_PASSWORD) is None

    def test_reset_email_from_space_opens_the_page_in_the_app(self, owner, settings):
        settings.WEB_URL = settings.APP_BASE_URL = "https://plane.example.com"
        with patch("plane.authentication.views.space.password_management.forgot_password.delay") as send:
            Browser().post("/auth/spaces/forgot-password/", {"email": EMAIL})
        assert send.call_args.args[-1] == "https://plane.example.com"


@pytest.mark.contract
class TestAdminSignInAnswers:
    def test_missing_and_existing_accounts_get_the_same_answers(self, owner):
        answers = []
        for email in (EMAIL, "nobody-limit@plane.so"):
            browser = Browser()
            answers.append([browser.sign_in(ADMIN, "wrong", email) for _ in range(LIMIT + 2)])
        assert answers[0] == answers[1] == ["ADMIN_AUTHENTICATION_FAILED"] * LIMIT + [LIMITED] * 2
