# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import MagicMock, patch

import pytest
from django.db.models import Q
from rest_framework import status
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from plane.api.views.issue import IssueSearchEndpoint


@pytest.mark.unit
class TestIssueSearchQueryParamAlias:
    def setup_method(self):
        self.factory = APIRequestFactory()
        self.view = IssueSearchEndpoint()

    def _call(self, query_string):
        wsgi_request = self.factory.get(f"/api/v1/workspaces/test-ws/work-items/search/{query_string}")
        request = Request(wsgi_request)
        request.user = MagicMock()
        request.user.id = "00000000-0000-0000-0000-000000000001"
        self.view.request = request
        return self.view.get(request, slug="test-ws")

    def _mock_queryset(self):
        qs = MagicMock()
        qs.filter.return_value = qs
        qs.distinct.return_value = qs
        qs.values.return_value = qs
        qs.__getitem__.return_value = []
        return qs

    @patch("plane.api.views.issue.Exists")
    @patch("plane.api.views.issue.visible_issue_q", return_value=Q())
    @patch("plane.api.views.issue.Issue.issue_objects.filter")
    def test_accepts_q_param_as_search_alias(self, mock_filter, _mock_visible, _mock_exists):
        qs = self._mock_queryset()
        mock_filter.return_value = qs

        response = self._call("?q=mwan")

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {"issues": []}
        assert "mwan" in str(mock_filter.call_args_list)

    @patch("plane.api.views.issue.Exists")
    @patch("plane.api.views.issue.visible_issue_q", return_value=Q())
    @patch("plane.api.views.issue.Issue.issue_objects.filter")
    def test_search_param_takes_precedence_over_q(self, mock_filter, _mock_visible, _mock_exists):
        qs = self._mock_queryset()
        mock_filter.return_value = qs

        response = self._call("?search=primary&q=secondary")

        assert response.status_code == status.HTTP_200_OK
        calls = str(mock_filter.call_args_list)
        assert "primary" in calls
        assert "secondary" not in calls

    def test_empty_search_and_q_returns_empty_list(self):
        response = self._call("?search=&q=")

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {"issues": []}
