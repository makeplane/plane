import base64
from datetime import timedelta
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from plane.app.views.base import BaseAPIView
from django.conf import settings

from plane.db.models import Profile, User, WorkspaceMember
from plane.db.models.workspace import Team
from plane.rbac.credentials import generate_temporary_password, issue_member_credential
from plane.rbac.pdf import build_credentials_pdf
from plane.rbac.bootstrap import (
    apply_company_template,
    apply_role_template,
    assign_role,
    ensure_workspace_rbac,
    remove_role_assignment,
)
from plane.rbac.catalog import COMPANY_TYPE_TEMPLATES
from plane.rbac.models import WorkspaceCompanyType
from plane.rbac.models import PermissionGroup, Role, RoleAssignment, TeamMembership
from plane.rbac.permissions import (
    get_user_permissions,
    get_workspace_for_slug,
    has_permission,
    is_workspace_it_admin,
    require_it_admin,
    require_permission,
)
from plane.rbac.serializers import (
    PermissionGroupSerializer,
    PermissionSerializer,
    RoleSerializer,
    TeamSerializer,
)


class PermissionCatalogEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.view")
    def get(self, request, slug):
        from plane.rbac.bootstrap import sync_permission_catalog

        permissions = sync_permission_catalog().values()
        data = PermissionSerializer(sorted(permissions, key=lambda p: (p.module, p.key)), many=True).data
        grouped = {}
        for item in data:
            grouped.setdefault(item["module"], []).append(item)
        return Response({"permissions": data, "grouped": grouped}, status=status.HTTP_200_OK)


class MyPermissionsEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        if workspace is None:
            return Response({"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND)
        if not WorkspaceMember.objects.filter(
            workspace=workspace, member=request.user, is_active=True, deleted_at__isnull=True
        ).exists():
            return Response({"error": "You are not a member of this workspace."}, status=status.HTTP_403_FORBIDDEN)
        assignment = (
            RoleAssignment.objects.filter(workspace=workspace, user=request.user, is_active=True)
            .select_related("role")
            .first()
        )
        return Response(
            {
                "permissions": sorted(get_user_permissions(request.user, workspace)),
                "role": (
                    {
                        "id": str(assignment.role.id),
                        "name": assignment.role.name,
                        "base_role": assignment.role.base_role,
                    }
                    if assignment
                    else None
                ),
            },
            status=status.HTTP_200_OK,
        )


class PermissionGroupListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        groups = PermissionGroup.objects.filter(workspace=workspace).prefetch_related("permissions")
        return Response(PermissionGroupSerializer(groups, many=True).data, status=status.HTTP_200_OK)

    @require_permission("rbac.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = PermissionGroupSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response(
                    {"error": "A permission group with this name already exists."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PermissionGroupDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        group = PermissionGroup.objects.filter(workspace=workspace, pk=pk).prefetch_related("permissions").first()
        if group is None:
            return Response({"error": "Permission group not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PermissionGroupSerializer(group).data, status=status.HTTP_200_OK)

    @require_permission("rbac.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        group = PermissionGroup.objects.filter(workspace=workspace, pk=pk).prefetch_related("permissions").first()
        if group is None:
            return Response({"error": "Permission group not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = PermissionGroupSerializer(
            group, data=request.data, partial=True, context={"workspace": workspace}
        )
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response(
                    {"error": "A permission group with this name already exists."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("rbac.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        group = PermissionGroup.objects.filter(workspace=workspace, pk=pk).first()
        if group is None:
            return Response({"error": "Permission group not found."}, status=status.HTTP_404_NOT_FOUND)
        PermissionGroup.objects.filter(pk=group.pk).update(deleted_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoleListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        ensure_workspace_rbac(workspace)
        roles = Role.objects.filter(workspace=workspace).prefetch_related(
            "permissions", "permission_groups__permissions"
        )
        return Response(RoleSerializer(roles, many=True).data, status=status.HTTP_200_OK)

    @require_permission("rbac.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = RoleSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "A role with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class RoleDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        role = Role.objects.filter(workspace=workspace, pk=pk).prefetch_related(
            "permissions", "permission_groups__permissions"
        ).first()
        if role is None:
            return Response({"error": "Role not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(RoleSerializer(role).data, status=status.HTTP_200_OK)

    @require_permission("rbac.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        role = Role.objects.filter(workspace=workspace, pk=pk).prefetch_related(
            "permissions", "permission_groups__permissions"
        ).first()
        if role is None:
            return Response({"error": "Role not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = RoleSerializer(role, data=request.data, partial=True, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "A role with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("rbac.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        role = Role.objects.filter(workspace=workspace, pk=pk).first()
        if role is None:
            return Response({"error": "Role not found."}, status=status.HTTP_404_NOT_FOUND)
        if role.is_default:
            return Response(
                {"error": "Default roles cannot be deleted. Rename or edit them instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        Role.objects.filter(pk=role.pk).update(deleted_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberRoleListEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def _serialize_member(self, workspace, member):
        assignment = (
            RoleAssignment.objects.filter(workspace=workspace, user=member.member, is_active=True)
            .select_related("role")
            .first()
        )
        team_memberships = TeamMembership.objects.filter(
            workspace=workspace, member=member.member, is_active=True
        ).select_related("team", "role")
        return {
            "user_id": str(member.member_id),
            "email": member.member.email,
            "display_name": member.member.display_name,
            "legacy_role": member.role,
            "role": (
                {
                    "id": str(assignment.role.id),
                    "name": assignment.role.name,
                    "base_role": assignment.role.base_role,
                    "color": assignment.role.color,
                }
                if assignment
                else None
            ),
            "is_owner": workspace.owner_id == member.member_id,
            "teams": [
                {
                    "team_id": str(tm.team_id),
                    "team_name": tm.team.name,
                    "is_lead": tm.is_lead,
                    "role_id": str(tm.role_id) if tm.role_id else None,
                }
                for tm in team_memberships
            ],
            "permissions": sorted(get_user_permissions(member.member, workspace)),
        }

    @require_permission("rbac.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        members = WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, deleted_at__isnull=True
        ).select_related("member")
        return Response(
            [self._serialize_member(workspace, member) for member in members],
            status=status.HTTP_200_OK,
        )


class MemberRoleUpdateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.manage")
    def patch(self, request, slug, user_id):
        workspace = get_workspace_for_slug(slug)
        member = WorkspaceMember.objects.filter(
            workspace=workspace, member_id=user_id, is_active=True, deleted_at__isnull=True
        ).select_related("member").first()
        if member is None:
            return Response({"error": "Workspace member not found."}, status=status.HTTP_404_NOT_FOUND)
        if "role_id" not in request.data:
            return Response({"error": "role_id is required (use null to remove role)."}, status=status.HTTP_400_BAD_REQUEST)

        role_id = request.data.get("role_id")
        assignment = None
        if role_id is None:
            remove_role_assignment(workspace, member.member, actor=request.user)
        else:
            role = Role.objects.filter(workspace=workspace, id=role_id).first()
            if role is None:
                return Response({"error": "Role not found in this workspace."}, status=status.HTTP_400_BAD_REQUEST)
            if workspace.owner_id == member.member_id and role.base_role != 20:
                return Response(
                    {"error": "The workspace owner must keep an admin-level role."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            assignment = assign_role(workspace, member.member, role, actor=request.user)

        serializer = MemberRoleListEndpoint()
        return Response(serializer._serialize_member(workspace, member), status=status.HTTP_200_OK)


class TeamListCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("teams.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        teams = Team.objects.filter(workspace=workspace).prefetch_related("governance_memberships__member", "governance_memberships__role")
        return Response(TeamSerializer(teams, many=True).data, status=status.HTTP_200_OK)

    @require_permission("teams.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        serializer = TeamSerializer(data=request.data, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "A team with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TeamDetailEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("teams.view")
    def get(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        team = Team.objects.filter(workspace=workspace, pk=pk).first()
        if team is None:
            return Response({"error": "Team not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(TeamSerializer(team).data, status=status.HTTP_200_OK)

    @require_permission("teams.manage")
    def patch(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        team = Team.objects.filter(workspace=workspace, pk=pk).first()
        if team is None:
            return Response({"error": "Team not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TeamSerializer(team, data=request.data, partial=True, context={"workspace": workspace})
        if serializer.is_valid():
            try:
                serializer.save()
            except IntegrityError:
                return Response({"error": "A team with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @require_permission("teams.manage")
    def delete(self, request, slug, pk):
        workspace = get_workspace_for_slug(slug)
        team = Team.objects.filter(workspace=workspace, pk=pk).first()
        if team is None:
            return Response({"error": "Team not found."}, status=status.HTTP_404_NOT_FOUND)
        TeamMembership.objects.filter(team=team).update(is_active=False, deleted_at=timezone.now())
        Team.objects.filter(pk=team.pk).update(deleted_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceDirectoryEndpoint(BaseAPIView):
    """Minimal member directory for assignment pickers in governance modules."""

    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        if workspace is None:
            return Response({"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND)
        member = WorkspaceMember.objects.filter(
            workspace=workspace, member=request.user, is_active=True, deleted_at__isnull=True
        ).first()
        if member is None:
            return Response({"error": "You are not a member of this workspace."}, status=status.HTTP_403_FORBIDDEN)
        allowed = any(
            has_permission(request.user, workspace, key)
            for key in ("members.view", "teams.view", "rbac.view", "recurring.manage", "mee.manage")
        )
        if not allowed:
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        members = WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, deleted_at__isnull=True
        ).select_related("member")
        return Response(
            [
                {
                    "user_id": str(item.member_id),
                    "email": item.member.email,
                    "display_name": item.member.display_name,
                    "legacy_role": item.role,
                }
                for item in members
            ],
            status=status.HTTP_200_OK,
        )


class RoleTemplateApplyEndpoint(BaseAPIView):
    """One-click application of the reusable organization role template."""

    permission_classes = [IsAuthenticated]

    @require_permission("rbac.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        update_existing = bool(request.data.get("update_existing", True))
        roles = apply_role_template(workspace, update_existing=update_existing)
        serialized = RoleSerializer(roles, many=True).data
        return Response(
            {"applied": True, "count": len(serialized), "roles": serialized},
            status=status.HTTP_200_OK,
        )


class MemberCreateEndpoint(BaseAPIView):
    """Create a workspace member account with a 24-hour temporary password."""

    permission_classes = [IsAuthenticated]

    MEMBER_TYPES = {
        "admin": 20,
        "member": 15,
        "guest": 5,
    }

    @require_permission("members.manage")
    @require_it_admin()
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        email = str(request.data.get("email") or "").strip().lower()
        role_id = request.data.get("role_id")
        member_type = str(request.data.get("member_type") or "member").strip().lower()

        try:
            validate_email(email)
        except ValidationError:
            return Response({"error": "A valid email address is required."}, status=status.HTTP_400_BAD_REQUEST)

        if member_type not in self.MEMBER_TYPES:
            return Response(
                {"error": "member_type must be admin, member or guest."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not role_id:
            return Response({"error": "role_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        role = Role.objects.filter(workspace=workspace, id=role_id).first()
        if role is None:
            return Response({"error": "Role not found in this workspace."}, status=status.HTTP_400_BAD_REQUEST)

        if User.objects.filter(email__iexact=email).exists():
            return Response({"error": "A user with this email already exists."}, status=status.HTTP_400_BAD_REQUEST)

        temporary_password = generate_temporary_password()
        member_role_code = self.MEMBER_TYPES[member_type]

        try:
            with transaction.atomic():
                user = User.objects.create(
                    email=email,
                    username=uuid4().hex,
                    first_name=email.split("@")[0][:150],
                    is_active=True,
                    is_password_autoset=False,
                    is_email_verified=True,
                )
                user.set_password(temporary_password)
                user.save()

                profile, _ = Profile.objects.get_or_create(user=user)
                profile.is_onboarded = True
                profile.onboarding_step = {
                    "workspace_join": True,
                    "profile_complete": True,
                    "workspace_create": True,
                    "workspace_invite": True,
                }
                profile.last_workspace_id = workspace.id
                profile.save()

                WorkspaceMember.objects.create(
                    workspace=workspace,
                    member=user,
                    role=member_role_code,
                    company_role=role.name,
                )
                assign_role(workspace, user, role, actor=request.user)
                # The explicitly selected access type wins over the role's compatibility level.
                WorkspaceMember.objects.filter(workspace=workspace, member=user).update(
                    role=member_role_code
                )
                credential = issue_member_credential(workspace, user, role=role, actor=request.user)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        expires_at = credential.expires_at
        web_url = settings.WEB_URL or settings.APP_BASE_URL or "http://localhost:8051"
        pdf_bytes = build_credentials_pdf(
            organization_name=workspace.name,
            email=email,
            temporary_password=temporary_password,
            expires_at=expires_at,
            role_name=role.name,
            access_type=member_type,
            web_url=web_url,
        )
        member = WorkspaceMember.objects.select_related("member").get(workspace=workspace, member=user)
        serialized = MemberRoleListEndpoint()._serialize_member(workspace, member)
        return Response(
            {
                "member": serialized,
                "account_created": True,
                "email": email,
                "temporary_password": temporary_password,
                "expires_at": expires_at.isoformat(),
                "expires_in_hours": 24,
                "role": {"id": str(role.id), "name": role.name},
                "member_type": member_type,
                "guide": (
                    "Share this PDF with the invited user. They must sign in with the email and temporary "
                    "password, then change their password immediately. The temporary password expires in 24 hours."
                ),
                "credential_pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
                "credential_pdf_filename": f"taskika-credentials-{email.replace('@', '-at-')}.pdf",
            },
            status=status.HTTP_201_CREATED,
        )


class CompanyTypeListEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.view")
    def get(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        current = WorkspaceCompanyType.objects.filter(workspace=workspace).first()
        data = []
        for template in COMPANY_TYPE_TEMPLATES:
            data.append(
                {
                    "key": template["key"],
                    "name": template["name"],
                    "description": template["description"],
                    "roles": [
                        {
                            "name": role["name"],
                            "description": role["description"],
                            "base_role": role["base_role"],
                        }
                        for role in template["roles"]
                    ],
                    "groups": list(template["groups"].keys()),
                }
            )
        return Response(
            {
                "current": (
                    {
                        "key": current.template_key,
                        "name": current.template_name,
                        "applied_at": current.applied_at,
                    }
                    if current
                    else None
                ),
                "company_types": data,
            },
            status=status.HTTP_200_OK,
        )


class CompanyTypeApplyEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    @require_permission("rbac.manage")
    def post(self, request, slug):
        workspace = get_workspace_for_slug(slug)
        template_key = request.data.get("template_id") or request.data.get("key")
        if not template_key:
            return Response({"error": "template_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = apply_company_template(workspace, template_key)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "applied": True,
                "company_type": {
                    "key": result["company_type"].template_key,
                    "name": result["company_type"].template_name,
                },
                "roles": RoleSerializer(result["roles"], many=True).data,
                "permission_groups": [
                    {"id": str(group.id), "name": group.name} for group in result["groups"]
                ],
            },
            status=status.HTTP_200_OK,
        )
