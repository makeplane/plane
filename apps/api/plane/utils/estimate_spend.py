# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Rules for the actual spend recorded against a work item.

Time and cost spend come from logged time (see ``logged_time``) and cannot be typed in.
Categories and points pick a value from their own scale.
"""

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import EstimatePoint
from plane.utils.logged_time import LOGGED_SPEND_MESSAGE, LOGGED_SPEND_TYPES


def parse_spend(estimate, data):
    """Return the fields to store for this estimate, or None when the spend is being cleared."""
    if estimate.type in LOGGED_SPEND_TYPES:
        raise serializers.ValidationError({"error": LOGGED_SPEND_MESSAGE})

    point_id = data.get("estimate_point_id")
    if not point_id:
        return None
    point = EstimatePoint.objects.filter(pk=point_id, estimate_id=estimate.pk).first()
    if point is None:
        raise serializers.ValidationError({"error": "Estimate point not found"})
    return {"estimate_point": point, "amount": None}
