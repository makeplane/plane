# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import hmac
import os

# Django imports
from django.contrib.auth import get_user_model
from django.http import HttpResponseRedirect, JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

# Module imports
from plane.app.permissions import ROLE
from plane.authentication.adapter.error import AuthenticationException
from plane.authentication.provider.credentials.kipps_sso import KippsSSOProvider
from plane.authentication.utils.host import base_host
from plane.authentication.utils.login import user_login
from plane.authentication.utils.user_auth_workflow import post_user_auth_workflow
from plane.db.models import (
    DEFAULT_STATES,
    APIToken,
    Profile,
    Project,
    ProjectMember,
    State,
    Workspace,
    WorkspaceMember,
)
from plane.utils.path_validator import get_safe_redirect_url

# Fixed identifier/name for the single project every Kipps-provisioned
# workspace gets — transcript tasks all live in this one project, there's no
# per-project picker in the Kipps-side UI.
TRANSCRIPT_TASKS_PROJECT_IDENTIFIER = "TASKS"
TRANSCRIPT_TASKS_PROJECT_NAME = "Transcript Tasks"


def _create_default_project(user, workspace):
    project = Project.objects.create(
        name=TRANSCRIPT_TASKS_PROJECT_NAME,
        identifier=TRANSCRIPT_TASKS_PROJECT_IDENTIFIER,
        workspace=workspace,
        created_by=user,
    )
    ProjectMember.objects.create(project=project, member=user, role=ROLE.ADMIN.value)
    State.objects.bulk_create(
        [
            State(
                name=state["name"],
                color=state["color"],
                project=project,
                sequence=state["sequence"],
                workspace=workspace,
                group=state["group"],
                default=state.get("default", False),
                created_by=user,
            )
            for state in DEFAULT_STATES
        ]
    )
    return project


def _get_or_create_workspace(user, slug, name):
    workspace = Workspace.objects.filter(slug=slug).first()
    if workspace:
        WorkspaceMember.objects.get_or_create(
            workspace=workspace, member=user, defaults={"role": 15}
        )
        return workspace

    workspace = Workspace.objects.create(name=name[:80], slug=slug, owner=user)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=20)
    _create_default_project(user=user, workspace=workspace)
    return workspace


class KippsSSOEndpoint(View):
    def get(self, request):
        try:
            provider = KippsSSOProvider(
                request=request,
                code=request.GET.get("code", ""),
                callback=post_user_auth_workflow,
            )
            user = provider.authenticate()
            Profile.objects.get_or_create(user=user)
            user_login(request=request, user=user, is_app=True)
            _get_or_create_workspace(
                user=user,
                slug=provider.workspace_slug,
                name=provider.workspace_name,
            )
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=provider.next_path or f"/{provider.workspace_slug}",
                params={},
            )
        except AuthenticationException as e:
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=None,
                params=e.get_error_dict(),
            )
        return HttpResponseRedirect(url)


def _caller_is_trusted_kipps_service(request):
    """True only when the request carries the shared Kipps/Plane secret.
    Mirrors aibot's own internal-service-secret check so neither side trusts
    a bare workspace slug from an unauthenticated caller."""
    secret = os.environ.get("PLANE_SSO_SECRET", "")
    if not secret:
        return False
    provided = request.headers.get("X-Plane-Sso-Secret", "")
    return hmac.compare_digest(provided.encode(), secret.encode())


@method_decorator(csrf_exempt, name="dispatch")
class KippsWorkspaceProvisionEndpoint(View):
    """
    Internal, service-to-service endpoint. Given a Kipps user's email and the
    deterministic workspace slug/name for their org, ensures the workspace +
    default project + an API token exist, and returns enough for aibot to
    create Issues directly via Plane's API (no browser session needed).

    CSRF-exempt: this is authenticated by the shared secret header
    (_caller_is_trusted_kipps_service), not by a session/cookie, so Django's
    CSRF protection (which assumes a browser session) doesn't apply here.
    """

    def post(self, request):
        if not _caller_is_trusted_kipps_service(request):
            return JsonResponse({"error": "FORBIDDEN"}, status=403)

        email = request.POST.get("email") or request.GET.get("email")
        workspace_slug = request.POST.get("workspace_slug") or request.GET.get(
            "workspace_slug"
        )
        workspace_name = request.POST.get("workspace_name") or request.GET.get(
            "workspace_name"
        )
        if not email or not workspace_slug:
            return JsonResponse({"error": "email and workspace_slug are required"}, status=400)

        User = get_user_model()
        user, _created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": email,
                "is_password_autoset": True,
                "is_email_verified": True,
            },
        )
        Profile.objects.get_or_create(user=user)

        workspace = _get_or_create_workspace(
            user=user, slug=workspace_slug, name=workspace_name or workspace_slug
        )
        project = Project.objects.filter(
            workspace=workspace, identifier=TRANSCRIPT_TASKS_PROJECT_IDENTIFIER
        ).first()
        if not project:
            project = _create_default_project(user=user, workspace=workspace)

        api_token, _created = APIToken.objects.get_or_create(
            user=user,
            workspace=workspace,
            defaults={"label": "kipps-transcript-tasks"},
        )

        return JsonResponse(
            {
                "workspace_id": str(workspace.id),
                "workspace_slug": workspace.slug,
                "project_id": str(project.id),
                "api_token": api_token.token,
            }
        )
