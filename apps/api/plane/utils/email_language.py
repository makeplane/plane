# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which wording of a transactional mail a recipient gets."""

# Module imports
from plane.license.utils.language import get_user_language

# Subjects of the mails that have their own template under templates/emails/<language>/
SUBJECTS = {
    "fa": {
        "magic_signin": "کد ورود شما به Projia: {code}",
        "email_verification": "نشانی ایمیل تازه‌تان را تأیید کنید",
        "forgot_password": "درخواست گذرواژهٔ تازه برای حساب Projia",
        "workspace_invitation": "{inviter} شما را به فضای کاری {workspace} در Projia دعوت کرد",
        "project_invitation": "{inviter} شما را به پروژهٔ {project} در Projia دعوت کرد",
        "email_updated": "نشانی ایمیل شما در Projia تغییر کرد",
    }
}


def localize_email(email: str, template: str, subject: str, key: str | None = None, **values) -> tuple[str, str]:
    """(subject, template path) for `email`; `subject` and `template` are the English ones.

    `key` names the subject when it differs from the template's file name.
    """
    language = get_user_language(email)
    name = template.rsplit("/", 1)[-1].removesuffix(".html")
    localized = SUBJECTS.get(language, {}).get(key or name)
    if not localized:
        return subject, template
    return localized.format(**values), f"emails/{language}/{name}.html"
