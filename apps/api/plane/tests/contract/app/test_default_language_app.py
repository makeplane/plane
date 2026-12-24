# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.core.cache import cache
from django.utils import timezone

from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration

pytestmark = pytest.mark.contract

CONFIGURATIONS_URL = "/api/instances/configurations/"


@pytest.fixture
def instance(db):
    cache.clear()
    InstanceConfiguration.objects.update_or_create(
        key="DEFAULT_LANGUAGE", defaults={"value": "en", "category": "GENERAL"}
    )
    return Instance.objects.create(
        instance_name="Test",
        instance_id="test-instance",
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.mark.django_db
class TestDefaultLanguageSetting:
    def test_admin_sets_it_and_everyone_reads_it(self, instance, create_user, session_client, api_client):
        InstanceAdmin.objects.create(instance=instance, user=create_user, role=20)

        response = session_client.patch(CONFIGURATIONS_URL, {"DEFAULT_LANGUAGE": "fa"}, format="json")

        assert response.status_code == 200
        assert api_client.get("/api/instances/").json()["config"]["default_language"] == "fa"

    def test_rejects_an_unsupported_language(self, instance, create_user, session_client):
        InstanceAdmin.objects.create(instance=instance, user=create_user, role=20)

        response = session_client.patch(CONFIGURATIONS_URL, {"DEFAULT_LANGUAGE": "xx"}, format="json")

        assert response.status_code == 400
        assert InstanceConfiguration.objects.get(key="DEFAULT_LANGUAGE").value == "en"

    def test_only_instance_admins_may_change_it(self, instance, session_client):
        response = session_client.patch(CONFIGURATIONS_URL, {"DEFAULT_LANGUAGE": "fa"}, format="json")

        assert response.status_code == 403
