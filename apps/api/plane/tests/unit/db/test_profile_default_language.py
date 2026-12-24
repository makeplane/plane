# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.db.models import Profile, User
from plane.license.models import InstanceConfiguration
from plane.license.utils.language import get_default_language, get_user_language

pytestmark = pytest.mark.unit


def set_default_language(value):
    InstanceConfiguration.objects.update_or_create(
        key="DEFAULT_LANGUAGE", defaults={"value": value, "category": "GENERAL"}
    )


@pytest.fixture
def user(db):
    return User.objects.create(email="lang-user@example.com", username="languser")


@pytest.mark.django_db
class TestDefaultLanguage:
    def test_english_without_a_setting(self, user):
        profile = Profile.objects.create(user=user)
        assert get_default_language() == "en"
        assert profile.language == "en"
        assert profile.calendar_system == "gregorian"
        assert profile.start_of_the_week == Profile.SUNDAY

    def test_new_profile_follows_a_persian_instance(self, user):
        set_default_language("fa")
        profile = Profile.objects.create(user=user)
        assert profile.language == "fa"
        assert profile.calendar_system == "persian"
        assert profile.start_of_the_week == Profile.SATURDAY

    def test_explicit_choices_win(self, user):
        set_default_language("fa")
        profile = Profile.objects.create(user=user, language="en", start_of_the_week=Profile.MONDAY)
        assert profile.language == "en"
        assert profile.calendar_system == "gregorian"
        assert profile.start_of_the_week == Profile.MONDAY

    def test_existing_profile_keeps_its_language(self, user):
        profile = Profile.objects.create(user=user)
        set_default_language("fa")
        profile.save()
        assert Profile.objects.get(pk=profile.pk).language == "en"

    def test_unsupported_value_falls_back(self, db):
        set_default_language("xx")
        assert get_default_language() == "en"

    def test_mail_language_prefers_the_account(self, user):
        set_default_language("fa")
        assert get_user_language("nobody@example.com") == "fa"
        Profile.objects.create(user=user, language="fr")
        assert get_user_language("Lang-User@example.com") == "fr"
