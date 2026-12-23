# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.db.models import ProjectMember, Page, Project
from plane.app.permissions import ROLE


from rest_framework.permissions import BasePermission, SAFE_METHODS


# Permission Mappings for workspace members
ADMIN = ROLE.ADMIN.value
MANAGER = ROLE.MANAGER.value
MEMBER = ROLE.MEMBER.value
GUEST = ROLE.GUEST.value


class ProjectPagePermission(BasePermission):
    """
    Custom permission to control access to pages within a workspace
    based on user roles, page visibility (public/private), and feature flags.
    """

    def has_permission(self, request, view):
        """
        Check basic project-level permissions before checking object-level permissions.
        """
        if request.user.is_anonymous:
            return False

        user_id = request.user.id
        slug = view.kwargs.get("slug")
        page_id = view.kwargs.get("page_id")
        project_id = view.kwargs.get("project_id")
        # The delete rule is a configurable capability, so it needs the URL's project.
        self._scope = (slug, project_id)
        # making a page (new or a copy) is its own capability; other POSTs change an existing one
        self._creates_page = request.method == "POST" and (
            getattr(view, "action", None) == "create" or getattr(view, "creates_page", False)
        )
        if self._creates_page:
            role = self._check_project_member_access(request, slug, project_id)
            if not role or not self._page_create_allowed(role):
                return False

        # Hook for extended validation
        extended_access, role = self._check_access_and_get_role(request, slug, project_id)
        if extended_access is False:
            return False

        if page_id:
            # Scope the page to the project in the URL. Resolving the page by
            # workspace + page_id alone allowed a member of one project to read
            # pages belonging to another project in the same workspace
            # (GHSA-g49r / GHSA-ghcr). Require an *active* ProjectPage link (both
            # conditions on the same relation so they match one row) so a page
            # removed from the project (soft-deleted link) is also denied.
            page = Page.objects.filter(
                id=page_id,
                workspace__slug=slug,
                project_pages__project_id=project_id,
                project_pages__deleted_at__isnull=True,
            ).first()
            if page is None:
                return False

            # Allow access if the user is the owner of the page
            if page.owned_by_id == user_id:
                return True

            # Guests can only access pages they own unless the project enables
            # guest_view_all_features.
            if role == GUEST and not Project.objects.filter(pk=project_id, guest_view_all_features=True).exists():
                return False

            # Handle private page access
            if page.access == Page.PRIVATE_ACCESS:
                return self._has_private_page_action_access(request, slug, page, project_id)

        # Handle public page access
        return self._has_public_page_action_access(request, role)

    def _check_project_member_access(self, request, slug, project_id):
        """
        Check if the user is a project member.
        """
        return (
            ProjectMember.objects.filter(
                member=request.user,
                workspace__slug=slug,
                is_active=True,
                project_id=project_id,
            )
            .values_list("role", flat=True)
            .first()
        )

    def _check_access_and_get_role(self, request, slug, project_id):
        """
        Hook for extended access checking
        Returns: True (allow), False (deny), None (continue with normal flow)
        """
        role = self._check_project_member_access(request, slug, project_id)
        if not role:
            return False, None
        return True, role

    def _has_private_page_action_access(self, request, slug, page, project_id):
        """
        Check access to private pages. Override for feature flag logic.
        """
        # Base implementation: only owner can access private pages
        return False

    def _check_project_action_access(self, request, role):
        method = request.method

        # Making a page follows page.create; the other POSTs need a role that may edit
        if method == "POST":
            if self._creates_page or role in [ADMIN, MANAGER, MEMBER]:
                return True
            return False

        # Safe methods (GET, HEAD, OPTIONS) allowed for all active roles
        if method in SAFE_METHODS:
            if role in [ADMIN, MANAGER, MEMBER, GUEST]:
                return True
            return False

        # PUT/PATCH: Admins and members can update
        if method in ["PUT", "PATCH"]:
            if role in [ADMIN, MANAGER, MEMBER]:
                return True
            return False

        # DELETE: a configurable capability; baseline is admin only
        if method == "DELETE":
            return self._page_delete_allowed(role)

        # Deny by default
        return False

    def _page_create_allowed(self, role):
        """Whether the project role may make pages (the configurable page.create capability)."""
        return self._page_capability_allowed("page.create", role)

    def _page_delete_allowed(self, role):
        """Whether the project role may delete pages (the configurable page.delete capability)."""
        # Imported here: the project roles module imports the billing services, which import this package.
        return self._page_capability_allowed("page.delete", role)

    def _page_capability_allowed(self, capability, role):
        # Imported here: the project roles module imports the billing services, which import this package.
        from plane.db.models import Project
        from plane.utils.access_policy import effective_allowed
        from plane.utils.project_roles import manager_role_enabled

        slug, project_id = self._scope
        project = Project.objects.select_related("workspace").filter(pk=project_id, workspace__slug=slug).first()
        if project is None:
            return False
        return effective_allowed(project.workspace, capability, role, manager_role_enabled(project.workspace))

    def _has_public_page_action_access(self, request, role):
        """
        Check if the user has permission to access a public page
        and can perform operations on the page.
        """
        project_member_exists = self._check_project_action_access(request, role)
        if not project_member_exists:
            return False
        return True
