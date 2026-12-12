# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project's currency and its cost attributes always say the same thing."""

# Module imports
from plane.db.models import Estimate, Project
from plane.db.models.estimate import EstimateType


def apply_project_currency(project) -> None:
    """Count the project's cost attributes in its currency. Amounts are relabelled, never converted."""
    Estimate.objects.filter(project_id=project.pk, type=EstimateType.COST).exclude(currency=project.currency).update(
        currency=project.currency
    )


def record_attribute_currency(estimate) -> None:
    """A saved cost attribute states the project's currency.

    With the capability on, the two already agree. Without it the attribute is where a currency is
    chosen, and the project follows.
    """
    if estimate.type == EstimateType.COST:
        Project.objects.filter(pk=estimate.project_id).exclude(currency=estimate.currency).update(
            currency=estimate.currency
        )
