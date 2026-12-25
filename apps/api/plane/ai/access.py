# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which models a workspace and each of its members may use.

The instance admin decides what exists. A workspace's managers then switch models off, for the whole
workspace or for one member. Only what is switched off is stored, so a new model is open to all."""

# Django imports
from django.core.exceptions import ValidationError
from django.db.models import Q

# Module imports
from plane.billing.services.entitlements import has_feature
from plane.db.models import AIModel, AIModelBlock

FLAG = "ai_model_access"


def offered():
    """Every model the instance admin has switched on."""
    return (
        AIModel.objects.filter(enabled=True, provider__enabled=True)
        .select_related("provider")
        .order_by("default_rank", "created_at")
    )


def available(workspace=None, user=None):
    """The models open here: to the workspace, and to ``user`` in it when one is given."""
    models = offered()
    if workspace is None or not has_feature(workspace, FLAG):
        return models
    mine = Q(user__isnull=True)
    if user is not None:
        mine |= Q(user=user)
    return models.exclude(pk__in=AIModelBlock.objects.filter(mine, workspace=workspace).values("model_id"))


def label_of(model) -> str:
    return model.label or model.model_id


def public(model) -> dict:
    """What a member may know of a model: not the service behind it."""
    return {
        "id": str(model.pk),
        "label": label_of(model),
        "context_length": model.context_length,
        "supports_tools": model.supports_tools,
        "supports_vision": model.supports_vision,
        "supports_video": model.supports_video,
        "supports_documents": model.supports_documents,
    }


def pick(workspace, user, model_id):
    """The model the user chose, or None when it is not one they may use."""
    try:
        return available(workspace, user).filter(pk=model_id).first()
    except (ValueError, TypeError, ValidationError):
        return None


def set_allowed(workspace, model, allowed: bool, user=None) -> None:
    rows = AIModelBlock.objects.filter(workspace=workspace, model=model, user=user)
    if allowed:
        rows.delete()
    elif not rows.exists():
        AIModelBlock.objects.bulk_create(
            [AIModelBlock(workspace=workspace, model=model, user=user)], ignore_conflicts=True
        )
