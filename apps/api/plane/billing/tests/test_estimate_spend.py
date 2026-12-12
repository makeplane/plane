# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""How actual spend is parsed per estimate system, and its plan gate."""

# Third party imports
import pytest
from rest_framework import serializers

# Module imports
from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import ESTIMATE_SPEND_FLAG_CODE, estimate_spend_rejection
from plane.db.models import Estimate, EstimatePoint, Project
from plane.utils.estimate_spend import parse_spend


@pytest.fixture
def project(workspace_factory):
    return Project.objects.create(name="Spend", identifier="SPD", workspace=workspace_factory(name="spend"))


def _estimate(project, kind):
    estimate = Estimate.objects.create(name=kind, type=kind, project=project, last_used=True)
    point = EstimatePoint.objects.create(estimate=estimate, project=project, key=1, value="5")
    return estimate, point


@pytest.mark.django_db
@pytest.mark.parametrize("kind", ["time", "cost"])
def test_time_and_cost_are_never_typed(project, kind):
    estimate, _point = _estimate(project, kind)

    for body in ({"amount": "27.5"}, {"amount": ""}, {}):
        with pytest.raises(serializers.ValidationError):
            parse_spend(estimate, body)


@pytest.mark.django_db
def test_points_pick_from_their_own_scale(project):
    points, point = _estimate(project, "points")
    _other, foreign = _estimate(project, "categories")

    assert parse_spend(points, {"estimate_point_id": point.id})["estimate_point"] == point
    assert parse_spend(points, {}) is None
    with pytest.raises(serializers.ValidationError):
        parse_spend(points, {"estimate_point_id": foreign.id})


@pytest.mark.django_db
def test_active_flag_without_grant_refuses(project):
    FeatureFlag.objects.update_or_create(code=ESTIMATE_SPEND_FLAG_CODE, defaults={"name": "spend", "is_active": True})

    assert estimate_spend_rejection(project.workspace) is not None
