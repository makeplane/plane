# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Checking and writing a skill someone typed, the same way for every scope."""

# Django imports
from django.db import IntegrityError, transaction

# Module imports
from plane.assistant import skills
from plane.db.models import AISkill

MAX_PER_PLACE = 100


def data_of(skill: AISkill, *, with_body: bool) -> dict:
    out = {
        "id": str(skill.pk),
        "scope": skill.scope,
        "name": skill.name,
        "description": skill.description,
        "enabled": skill.enabled,
        "forced": skill.forced,
        "everyone": skill.everyone,
    }
    if with_body:
        out["body"] = skill.body
    return out


def apply(skill: AISkill, data) -> None:
    """Sets the written fields from ``data``. Raises ValueError with what is wrong."""
    name = str(data.get("name", skill.name) or "").strip()
    description = str(data.get("description", skill.description) or "").strip()
    body = str(data.get("body", skill.body) or "").strip()
    if not name or len(name) > 64:
        raise ValueError("A name of up to 64 characters is required")
    if len(description) > 500:
        raise ValueError("A description is up to 500 characters")
    if not body or len(body) > skills.MAX_BODY:
        raise ValueError(f"The text is required, up to {skills.MAX_BODY} characters")
    skill.name, skill.description, skill.body = name, description, body
    for field in ("enabled", "forced", "everyone"):
        value = data.get(field, getattr(skill, field))
        if not isinstance(value, bool):
            raise ValueError(f"{field} must be true or false")
        setattr(skill, field, value)


def save(skill: AISkill) -> None:
    try:
        with transaction.atomic():
            skill.save()
    except IntegrityError:
        raise ValueError("There is already a skill with this name")
