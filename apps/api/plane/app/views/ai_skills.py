# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A member's skills, a workspace's skills, and the workspace's instructions to every assistant.

A member sees what they can use and their own. Managers also see and write the workspace's,
never anyone's personal ones."""

# Django imports
from django.core.exceptions import ValidationError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.assistant import skill_forms, skills
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import ai_features_rejection, has_feature
from plane.db.models import AIInstruction, AISkill, Project, Workspace, WorkspaceMember
from plane.utils.access_policy import Capability
from plane.utils.project_roles import has_workspace_capability

from .base import BaseAPIView


def _error(message: str, code: int = status.HTTP_400_BAD_REQUEST) -> Response:
    return Response({"error": message}, status=code)


class _Gated(BaseAPIView):
    flag = ""

    def gate(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = ai_features_rejection(workspace)
        if rejection is None and not has_feature(workspace, self.flag):
            rejection = {"error": "This feature is not part of your plan.", "code": "feature_not_in_plan"}
        manager = has_workspace_capability(request.user, workspace, Capability.AI_QUOTA_MANAGE)
        refusal = Response(rejection, status=status.HTTP_403_FORBIDDEN) if rejection else None
        return workspace, manager, refusal


class WorkspaceAISkillsEndpoint(_Gated):
    flag = skills.SKILLS_FLAG

    def _data(self, skill, user, manager) -> dict:
        mine = skill.scope == "user" and skill.owner_id == user.pk
        editable = mine or (manager and skill.scope == "workspace")
        out = skill_forms.data_of(skill, with_body=editable)
        out["editable"] = editable
        if manager and skill.scope == "workspace":
            out["members"] = [str(pk) for pk in skill.members.values_list("pk", flat=True)]
        return out

    def _list(self, workspace, user, manager) -> Response:
        rows = {skill.pk: skill for skill in skills.visible(workspace, user)}
        # the writer of a skill still sees it when it is switched off, or not assigned to them
        for skill in AISkill.objects.filter(scope="user", workspace=workspace, owner=user):
            rows[skill.pk] = skill
        if manager:
            for skill in AISkill.objects.filter(scope="workspace", workspace=workspace):
                rows[skill.pk] = skill
        places = ("workspace", "user", "instance", "system")
        ordered = sorted(rows.values(), key=lambda s: (places.index(s.scope), s.name))
        body = {"can_manage": manager, "skills": [self._data(s, user, manager) for s in ordered]}
        if manager:
            members = WorkspaceMember.objects.filter(
                workspace=workspace, is_active=True, member__is_bot=False
            ).select_related("member")
            body["members"] = [{"id": str(m.member_id), "name": m.member.display_name} for m in members]
        return Response(body)

    def _write(self, request, workspace, skill) -> None:
        """Applies the request to ``skill`` and saves it, with its audience."""
        skill_forms.apply(skill, request.data)
        members = None
        if skill.scope == "user":
            skill.forced, skill.everyone = False, True
        elif "members" in request.data:
            wanted = request.data["members"]
            if not isinstance(wanted, list):
                raise ValueError("members is a list")
            try:
                rows = WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member_id__in=wanted)
                members = [row.member_id for row in rows]
            except (ValueError, TypeError, ValidationError):
                raise ValueError("No such member")
            if len(members) != len(set(map(str, wanted))):
                raise ValueError("No such member")
        skill_forms.save(skill)
        if members is not None:
            skill.members.set(members)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace, manager, refusal = self.gate(request, slug)
        return refusal or self._list(workspace, request.user, manager)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace, manager, refusal = self.gate(request, slug)
        if refusal:
            return refusal
        scope = request.data.get("scope")
        if scope not in ("user", "workspace"):
            return _error("scope is user or workspace")
        if scope == "workspace" and not manager:
            return _error("You may not add workspace skills.", status.HTTP_403_FORBIDDEN)
        owner = request.user if scope == "user" else None
        if AISkill.objects.filter(scope=scope, workspace=workspace, owner=owner).count() >= skill_forms.MAX_PER_PLACE:
            return _error("There are too many skills here.")
        skill = AISkill(scope=scope, workspace=workspace, owner=owner, name="", body="")
        try:
            self._write(request, workspace, skill)
        except ValueError as error:
            return _error(str(error))
        return self._list(workspace, request.user, manager)


class WorkspaceAISkillEndpoint(WorkspaceAISkillsEndpoint):
    def _own(self, request, workspace, manager, pk):
        """A skill of this workspace the caller may change, or None."""
        skill = AISkill.objects.filter(pk=pk, workspace=workspace).first()
        if skill is None:
            return None
        if skill.scope == "user":
            return skill if skill.owner_id == request.user.pk else None
        return skill if manager else None

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, pk):
        workspace, manager, refusal = self.gate(request, slug)
        if refusal:
            return refusal
        skill = self._own(request, workspace, manager, pk)
        if skill is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            self._write(request, workspace, skill)
        except ValueError as error:
            return _error(str(error))
        return self._list(workspace, request.user, manager)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, pk):
        workspace, manager, refusal = self.gate(request, slug)
        if refusal:
            return refusal
        skill = self._own(request, workspace, manager, pk)
        if skill is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        skill.delete()
        return self._list(workspace, request.user, manager)


class WorkspaceAIInstructionsEndpoint(_Gated):
    flag = skills.INSTRUCTIONS_FLAG

    def _body(self, workspace) -> dict:
        texts = dict(AIInstruction.objects.filter(workspace=workspace).values_list("project_id", "text"))
        projects = Project.objects.filter(workspace=workspace, archived_at__isnull=True).order_by("name")
        return {
            "workspace": texts.get(None, ""),
            "max_length": skills.MAX_INSTRUCTION,
            "projects": [
                {"id": str(p.pk), "name": p.name, "identifier": p.identifier, "text": texts.get(p.pk, "")}
                for p in projects
            ],
        }

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace, manager, refusal = self.gate(request, slug)
        if refusal:
            return refusal
        if not manager:
            return _error("You may not manage AI instructions.", status.HTTP_403_FORBIDDEN)
        return Response(self._body(workspace))

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def put(self, request, slug):
        workspace, manager, refusal = self.gate(request, slug)
        if refusal:
            return refusal
        if not manager:
            return _error("You may not manage AI instructions.", status.HTTP_403_FORBIDDEN)
        text = str(request.data.get("text") or "").strip()
        if len(text) > skills.MAX_INSTRUCTION:
            return _error(f"Up to {skills.MAX_INSTRUCTION} characters")
        project = None
        if request.data.get("project"):
            try:
                project = Project.objects.filter(workspace=workspace, pk=request.data["project"]).first()
            except (ValueError, TypeError, ValidationError):
                project = None
            if project is None:
                return _error("No such project")
        rows = AIInstruction.objects.filter(workspace=workspace, project=project)
        if not text:
            rows.delete()
        else:
            AIInstruction.objects.update_or_create(
                workspace=workspace, project=project, defaults={"text": text, "updated_by": request.user}
            )
        return Response(self._body(workspace))
