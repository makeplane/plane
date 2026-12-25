# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python import
import os
from typing import Tuple

# Third party import
import requests

from rest_framework import status
from rest_framework.response import Response

# Module import
from plane.ai import client as ai_client
from plane.ai import quota as ai_quota
from plane.app.permissions import ROLE, allow_permission
from plane.assistant import skills
from plane.app.serializers import ProjectLiteSerializer, WorkspaceLiteSerializer
from plane.db.models import Project, Workspace
from plane.billing.services.entitlements import ai_features_rejection
from plane.license.utils.instance_value import get_configuration_value
from plane.utils.exception_logger import log_exception

from ..base import BaseAPIView


def generate_text(task, prompt, workspace, user, model=None, project_id=None) -> Tuple[str | None, Response | None]:
    """The text, or the response that says why there is none.

    Only the models the instance admin connected are used, and only those open to this person."""
    if not task:
        return None, Response({"error": "Task is required"}, status=status.HTTP_400_BAD_REQUEST)
    if not ai_client.is_configured():
        return None, Response(
            {"error": "No AI model is configured", "code": "not_configured"}, status=status.HTTP_400_BAD_REQUEST
        )
    # the workspace's rules stand above what the member asks here too
    rules = skills.instructions(workspace, user)
    messages = [{"role": "system", "content": rules}] if rules else []
    try:
        response = ai_client.complete(
            "default",
            [*messages, {"role": "user", "content": f"{task}\n{prompt}"}],
            model=model or None,
            workspace=workspace,
            user=user,
        )
        return ai_client.text_of(response), None
    except ai_client.ModelNotAllowed as error:
        return None, Response({"error": str(error), "code": "model_not_allowed"}, status=status.HTTP_403_FORBIDDEN)
    except ai_client.AIBusy as error:
        return None, Response({"error": str(error), "code": "ai_busy"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except ai_quota.QuotaExceeded as error:
        return None, Response(error.body(), status=status.HTTP_429_TOO_MANY_REQUESTS)
    except ai_client.AIError as error:
        log_exception(error)
        return None, Response(
            {"error": "An internal error has occurred."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class GPTIntegrationEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        workspace = Workspace.objects.filter(slug=slug).first()
        rejection = ai_features_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        text, failure = generate_text(
            request.data.get("task", False),
            request.data.get("prompt", False),
            workspace,
            request.user,
            request.data.get("model"),
        )
        if failure is not None:
            return failure

        workspace = Workspace.objects.get(slug=slug)
        project = Project.objects.get(pk=project_id)

        return Response(
            {
                "response": text,
                "response_html": text.replace("\n", "<br/>"),
                "project_detail": ProjectLiteSerializer(project).data,
                "workspace_detail": WorkspaceLiteSerializer(workspace).data,
            },
            status=status.HTTP_200_OK,
        )


class WorkspaceGPTIntegrationEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.filter(slug=slug).first()
        rejection = ai_features_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        text, failure = generate_text(
            request.data.get("task", False),
            request.data.get("prompt", False),
            workspace,
            request.user,
            request.data.get("model"),
        )
        if failure is not None:
            return failure

        return Response(
            {
                "response": text,
                "response_html": text.replace("\n", "<br/>"),
            },
            status=status.HTTP_200_OK,
        )


class UnsplashEndpoint(BaseAPIView):
    def get(self, request):
        (UNSPLASH_ACCESS_KEY,) = get_configuration_value(
            [
                {
                    "key": "UNSPLASH_ACCESS_KEY",
                    "default": os.environ.get("UNSPLASH_ACCESS_KEY"),
                }
            ]
        )
        # Check unsplash access key
        if not UNSPLASH_ACCESS_KEY:
            return Response([], status=status.HTTP_200_OK)

        # Query parameters
        query = request.GET.get("query", False)
        page = request.GET.get("page", 1)
        per_page = request.GET.get("per_page", 20)

        url = (
            f"https://api.unsplash.com/search/photos/?client_id={UNSPLASH_ACCESS_KEY}&query={query}&page=${page}&per_page={per_page}"
            if query
            else f"https://api.unsplash.com/photos/?client_id={UNSPLASH_ACCESS_KEY}&page={page}&per_page={per_page}"
        )

        headers = {"Content-Type": "application/json"}

        resp = requests.get(url=url, headers=headers)
        return Response(resp.json(), status=resp.status_code)
