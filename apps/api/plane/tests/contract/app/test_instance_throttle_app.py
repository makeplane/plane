# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GET /api/instances/ is left out of the anonymous throttle; the rest of the instance API is not.

Every full page load of web, admin and Space makes this call without a session it can read, so an
office behind one IP address ran into 30 a minute and the apps showed their start-up error.
"""

from uuid import uuid4

import pytest
from django.core.cache import cache
from django.core.cache.backends.locmem import LocMemCache
from django.utils import timezone
from rest_framework.throttling import SimpleRateThrottle

from plane.license.models import Instance

URL = "/api/instances/"
ANON_LIMIT = 30


@pytest.fixture(autouse=True)
def _isolated_caches(monkeypatch):
    # An own history and a clock that stands still: neither other tests nor a slow run change the count
    monkeypatch.setattr(SimpleRateThrottle, "cache", LocMemCache(f"throttle-{uuid4().hex}", {}))
    monkeypatch.setattr(SimpleRateThrottle, "timer", staticmethod(lambda: 1000.0))
    cache.delete(URL)
    yield
    cache.delete(URL)


@pytest.fixture
def instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestInstanceThrottle:
    def test_get_is_not_throttled(self, api_client, instance):
        codes = [api_client.get(URL).status_code for _ in range(ANON_LIMIT + 10)]

        assert codes == [200] * (ANON_LIMIT + 10)
        # nor does it use up the limit that the other anonymous routes share
        assert api_client.post(f"{URL}admins/sign-up-screen-visited/").status_code == 204

    @pytest.mark.parametrize(
        ("method", "url", "code"),
        [
            ("post", f"{URL}admins/sign-up-screen-visited/", 204),
            ("post", URL, 405),
            ("head", URL, 200),
        ],
    )
    def test_everything_else_is_still_throttled(self, api_client, instance, method, url, code):
        codes = [getattr(api_client, method)(url).status_code for _ in range(ANON_LIMIT + 1)]

        assert codes == [code] * ANON_LIMIT + [429]

    def test_query_string_does_not_bypass_the_cached_response(self, api_client, instance, django_assert_num_queries):
        first = api_client.get(URL)

        with django_assert_num_queries(0):
            second = api_client.get(f"{URL}?x={uuid4().hex}")

        assert second.json() == first.json()
