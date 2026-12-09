# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GET /api/public/anchor/<anchor>/issues/ with an out-of-range relative date filter.

``target_date=1000000_weeks;after;fromnow`` added a timedelta past ``date.max`` in
``date_filter`` and raised ``OverflowError`` (HTTP 500). The endpoint needs no login
and runs the filters before looking up the board, so any anchor triggered it.
"""

from datetime import date

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import DeployBoard, Project


@pytest.fixture
def board(db, workspace):
    project = Project.objects.create(name="Dates", identifier="DAT", workspace=workspace)
    return DeployBoard.objects.create(
        workspace=workspace, project=project, entity_name="project", entity_identifier=project.id
    )


def url(anchor):
    return f"/api/public/anchor/{anchor}/issues/"


def max_weeks_from_now():
    # The most weeks that can be added to today without passing 31 Dec 9999
    return (date.max - timezone.now().date()).days // 7


@pytest.mark.contract
@pytest.mark.django_db
def test_out_of_range_date_is_400_for_unknown_board():
    response = APIClient().get(url("not-a-real-board"), {"target_date": "1000000_weeks;after;fromnow"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"error": "The relative date filter is out of range"}


@pytest.mark.contract
@pytest.mark.django_db
def test_date_just_past_limit_is_400(board):
    response = APIClient().get(url(board.anchor), {"target_date": f"{max_weeks_from_now() + 1}_weeks;after;fromnow"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
@pytest.mark.django_db
def test_date_at_limit_is_200(board):
    response = APIClient().get(url(board.anchor), {"target_date": f"{max_weeks_from_now()}_weeks;after;fromnow"})

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.contract
@pytest.mark.django_db
def test_date_before_year_one_is_400(board):
    response = APIClient().get(url(board.anchor), {"target_date": "1000000_weeks;before;ago"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST
