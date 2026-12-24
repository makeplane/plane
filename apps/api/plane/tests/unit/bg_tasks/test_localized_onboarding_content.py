# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Mail and demo content a new person gets follow the language they will see."""

from unittest.mock import patch

import pytest
from django.core import mail
from django.template.loader import render_to_string

from plane.bgtasks.magic_link_code_task import magic_link
from plane.bgtasks.workspace_seed_task import read_seed_file
from plane.utils.email_language import SUBJECTS, localize_email

SEED_FILES = ["projects", "states", "labels", "cycles", "modules", "issues", "views", "pages"]


def speaking(language):
    return patch("plane.utils.email_language.get_user_language", return_value=language)


@pytest.mark.unit
def test_english_mail_is_unchanged():
    with speaking("en"):
        assert localize_email("a@b.co", "emails/auth/magic_signin.html", "Hello") == (
            "Hello",
            "emails/auth/magic_signin.html",
        )


@pytest.mark.unit
@pytest.mark.parametrize("name", ["magic_signin", "forgot_password", "workspace_invitation", "project_invitation"])
def test_persian_mail_has_its_own_right_to_left_template(name):
    with speaking("fa"):
        subject, template = localize_email(
            "a@b.co", f"emails/auth/{name}.html", "Hello", code="123", inviter="Sara", workspace="W", project="P"
        )
    assert subject != "Hello"
    assert template == f"emails/fa/{name}.html"
    assert 'dir="rtl"' in render_to_string(template, {"email": "a@b.co"})


@pytest.mark.unit
def test_every_persian_subject_has_a_template():
    for name in SUBJECTS["fa"]:
        template = "magic_signin" if name == "email_verification" else name
        assert render_to_string(f"emails/fa/{template}.html", {})


@pytest.mark.unit
def test_login_code_mail_is_sent_in_persian(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    configuration = ("localhost", "", "", "25", "0", "0", "team@projia.test")
    backend = "django.core.mail.backends.locmem.EmailBackend"
    with (
        speaking("fa"),
        patch("plane.bgtasks.magic_link_code_task.get_email_configuration", return_value=configuration),
        patch(
            "plane.bgtasks.magic_link_code_task.get_connection",
            side_effect=lambda **_: mail.get_connection(backend),
        ),
    ):
        mail.outbox = []
        magic_link("a@b.co", "magic_a@b.co", "abc-123")
    assert len(mail.outbox) == 1
    assert mail.outbox[0].subject == "کد ورود شما به Projia: abc-123"
    assert "کد یک‌بارمصرف" in mail.outbox[0].body


@pytest.mark.unit
@pytest.mark.parametrize("name", SEED_FILES)
def test_persian_demo_content_mirrors_the_english_structure(name):
    english = read_seed_file(f"{name}.json")
    persian = read_seed_file(f"{name}.json", "fa")
    references = ["id", "project_id", "state_id", "cycle_id", "module_ids", "labels", "type", "group"]
    assert [{k: row.get(k) for k in references} for row in persian] == [
        {k: row.get(k) for k in references} for row in english
    ]
    assert persian != english


@pytest.mark.unit
def test_a_language_without_its_own_demo_content_gets_english():
    assert read_seed_file("states.json", "fr") == read_seed_file("states.json")
