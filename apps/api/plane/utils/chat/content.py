# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The body of a message: sanitising it, reading its text and who it names."""

# Python imports
import uuid

# Third party imports
from bs4 import BeautifulSoup
from rest_framework import serializers

# Module imports
from plane.db.models import User
from plane.utils.content_validator import validate_html_content

MAX_TEXT_LENGTH = 10_000
MAX_HTML_LENGTH = 100_000


def _mentions(soup):
    return soup.find_all("mention-component", attrs={"entity_name": "user_mention"})


def mentioned_user_ids(body_html) -> set[str]:
    soup = BeautifulSoup(body_html or "", "html.parser")
    return {tag.get("entity_identifier") for tag in _mentions(soup) if tag.get("entity_identifier")}


def _plain_text(body_html) -> str:
    """The text a person reads, with each mention written as ``@name``."""
    soup = BeautifulSoup(body_html, "html.parser")
    tags = _mentions(soup)
    ids = [tag.get("entity_identifier", "") for tag in tags]
    names = {
        str(user_id): name
        for user_id, name in User.objects.filter(pk__in=[i for i in ids if _is_uuid(i)]).values_list(
            "id", "display_name"
        )
    }
    for tag, user_id in zip(tags, ids):
        tag.replace_with(f"@{names.get(user_id, '')}")
    return " ".join(soup.get_text(" ").replace("\u200b", "").split())


def _is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def _without_pictures(body_html: str) -> str:
    """A picture from elsewhere would tell its host who read the message; files are attached instead."""
    soup = BeautifulSoup(body_html, "html.parser")
    pictures = soup.find_all(["img", "image-component"])
    if not pictures:
        return body_html
    for tag in pictures:
        tag.decompose()
    return str(soup)


def clean_body(body_html: str, has_files: bool = False) -> tuple[str, str]:
    """(sanitised html, plain text) of a message, or a ``ValidationError``."""
    if len(body_html or "") > MAX_HTML_LENGTH:
        raise serializers.ValidationError({"body_html": "The message is too long"})
    valid, _, clean_html = validate_html_content(body_html or "")
    if not valid:
        raise serializers.ValidationError({"body_html": "The message could not be read"})
    clean_html = _without_pictures(clean_html or "")
    text = _plain_text(clean_html)
    if not text and not has_files:
        raise serializers.ValidationError({"body_html": "The message is empty"})
    if len(text) > MAX_TEXT_LENGTH:
        raise serializers.ValidationError({"body_html": "The message is too long"})
    return clean_html, text
