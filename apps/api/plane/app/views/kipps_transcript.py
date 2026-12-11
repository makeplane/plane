# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os

import requests
from django.conf import settings
from rest_framework import status
from rest_framework.response import Response

from plane.app.views.base import BaseAPIView


class KippsTranscriptSnippetEndpoint(BaseAPIView):
    """
    Session-authenticated proxy: the Plane frontend calls this (same-origin,
    normal cookie auth) to fetch a transcript snippet for the "Transcript"
    task panel. This view then calls aibot server-to-server with the shared
    internal secret, so that secret never reaches the browser.
    """

    def get(self, request):
        room_name = request.GET.get("room_name")
        line_index = request.GET.get("line_index")
        if not room_name or line_index is None:
            return Response(
                {"error": "room_name and line_index are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        kipps_api_url = os.environ.get("KIPPS_API_URL", "")
        internal_secret = os.environ.get("KIPPS_INTERNAL_API_SECRET", "")
        if not kipps_api_url or not internal_secret:
            return Response(
                {"error": "KIPPS_TRANSCRIPT_INTEGRATION_NOT_CONFIGURED"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            response = requests.get(
                f"{kipps_api_url}/transcript-tasks/transcript-snippet/",
                headers={"X-Internal-Api-Secret": internal_secret},
                params={"room_name": room_name, "line_index": line_index},
                timeout=10,
            )
        except requests.RequestException:
            return Response(
                {"error": "Failed to reach Kipps"}, status=status.HTTP_502_BAD_GATEWAY
            )

        return Response(response.json(), status=response.status_code)
