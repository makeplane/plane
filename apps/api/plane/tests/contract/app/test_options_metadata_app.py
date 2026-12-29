# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""OPTIONS answers 200 on endpoints whose view sets no ``serializer_class`` and describes the fields of the others."""

import pytest
from django.urls import reverse
from rest_framework import serializers, status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny
from rest_framework.test import APIRequestFactory


class NameSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=50)


class NameView(GenericAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = NameSerializer

    def post(self, request):
        raise NotImplementedError


class BrokenView(NameView):
    def get_serializer(self, *args, **kwargs):
        raise KeyError("project_id")


def options(view):
    return view.as_view()(APIRequestFactory().options("/"))


@pytest.mark.contract
class TestOptionsMetadata:
    @pytest.mark.django_db
    def test_endpoint_without_a_serializer_class(self, session_client, workspace):
        response = session_client.options(reverse("workspace-draft-issues", kwargs={"slug": workspace.slug}))

        assert response.status_code == status.HTTP_200_OK
        assert "actions" not in response.json()

    def test_fields_are_still_described(self):
        response = options(NameView)

        assert response.data["actions"]["POST"]["name"]["max_length"] == 50

    def test_a_serializer_that_fails_to_build_is_left_out(self):
        response = options(BrokenView)

        assert response.status_code == status.HTTP_200_OK
        assert "actions" not in response.data
