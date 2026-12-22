# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The god-mode flag catalogue shows every flag, not only the first page."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag

from plane.billing.tests.conftest import force_instance_admin_login

URL = "/api/billing/admin/feature-flags/"


@pytest.mark.django_db
def test_flag_list_returns_more_than_fifty(client, instance_admin):
    FeatureFlag.objects.bulk_create(
        [FeatureFlag(code=f"flag_{index:03d}", name=f"Flag {index}") for index in range(60)]
    )
    force_instance_admin_login(client, instance_admin)

    response = client.get(URL)

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["results"]) == 60
