# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Validation of an estimate system's type and currency, shared by every write path."""

# Third party imports
from rest_framework import serializers

# Module imports
from plane.billing.services.entitlements import estimate_type_rejection, project_currency_rejection
from plane.db.models import Project
from plane.db.models.estimate import EstimateCurrency, EstimateTimeUnit, EstimateType


def validate_estimate_type(estimate_type, currency, project_id) -> str:
    """Return the currency to store, or raise when the type may not be used."""
    if estimate_type not in EstimateType.values:
        raise serializers.ValidationError({"error": "Invalid estimate type"})

    project = Project.objects.select_related("workspace").filter(pk=project_id).first()
    rejection = estimate_type_rejection(project.workspace if project else None, estimate_type)
    if rejection is not None:
        raise serializers.ValidationError(rejection)

    if estimate_type != EstimateType.COST:
        return ""
    if currency not in EstimateCurrency.values:
        raise serializers.ValidationError({"error": "A cost estimate needs a supported currency"})
    if project and currency != project.currency and project_currency_rejection(project.workspace) is None:
        raise serializers.ValidationError(
            {"error": f"A cost estimate is counted in the project's currency ({project.currency})"}
        )
    return currency


def validate_time_unit(estimate_type, time_unit) -> str:
    """Return the time unit to store. A time estimate without one counts in hours."""
    if estimate_type != EstimateType.TIME:
        return ""
    if not time_unit:
        return EstimateTimeUnit.HOUR
    if time_unit not in EstimateTimeUnit.values:
        raise serializers.ValidationError({"error": "Unsupported time unit"})
    return time_unit
