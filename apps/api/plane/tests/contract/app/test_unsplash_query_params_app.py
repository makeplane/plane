# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests: the Unsplash proxy encodes caller values instead of pasting them into its URL."""

from unittest import mock

import pytest
from rest_framework import status


@pytest.mark.contract
class TestUnsplashProxy:
    @pytest.mark.django_db
    def test_query_values_are_sent_as_encoded_params(self, session_client):
        with (
            mock.patch("plane.app.views.external.base.get_configuration_value", return_value=("key",)),
            mock.patch("plane.app.views.external.base.requests.get") as get,
        ):
            get.return_value.json.return_value = {"results": []}
            get.return_value.status_code = 200
            response = session_client.get(
                "/api/unsplash/", {"query": "cats&client_id=other", "page": "2", "per_page": "5"}
            )

        assert response.status_code == status.HTTP_200_OK
        kwargs = get.call_args.kwargs
        assert kwargs["url"] == "https://api.unsplash.com/search/photos/"
        assert kwargs["params"] == {"client_id": "key", "query": "cats&client_id=other", "page": "2", "per_page": "5"}
        assert kwargs["allow_redirects"] is False
