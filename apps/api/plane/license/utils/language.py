# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance-wide default interface language.

A god admin picks it; it applies to people who have not chosen a language yet (visitors, new
accounts, mail to addresses without an account). Existing profiles keep their own language.
"""

# Python imports
import os

# Module imports
from plane.license.utils.instance_value import get_configuration_value

DEFAULT_LANGUAGE_KEY = "DEFAULT_LANGUAGE"

# Mirrors SUPPORTED_LANGUAGES in packages/i18n/src/constants/language.ts
SUPPORTED_LANGUAGES = ("en", "fr", "ru", "tr-TR", "zh-CN", "fa", "ar")
FALLBACK_LANGUAGE = "en"


def get_default_language() -> str:
    (language,) = get_configuration_value(
        [{"key": DEFAULT_LANGUAGE_KEY, "default": os.environ.get(DEFAULT_LANGUAGE_KEY, FALLBACK_LANGUAGE)}]
    )
    return language if language in SUPPORTED_LANGUAGES else FALLBACK_LANGUAGE


def get_user_language(email: str | None) -> str:
    """Language for something sent to `email`: the account's own choice, else the instance default."""
    from plane.db.models import Profile

    language = None
    if email:
        language = Profile.objects.filter(user__email__iexact=email).values_list("language", flat=True).first()
    return language or get_default_language()
