# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A workspace's AI usage and the caps on its members.

A member sees their own figures. Whoever may manage the quota also sees the workspace's and
everyone's, and sets the caps."""

# Django imports
from django.core.exceptions import ValidationError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.ai import packs, quota
from plane.app.permissions import ROLE, allow_permission
from plane.billing.api.permissions import PLAN_CHANGE_REFUSED, can_change_workspace_plan
from plane.billing.services import money
from plane.billing.services.entitlements import ai_features_rejection
from plane.db.models import AIMemberQuota, AIPackPurchase, AITokenPack, AIUsage, Workspace, WorkspaceMember
from plane.utils.access_policy import Capability
from plane.utils.project_roles import has_workspace_capability

from .base import BaseAPIView


def _may_manage(user, workspace) -> bool:
    return has_workspace_capability(user, workspace, Capability.AI_QUOTA_MANAGE)


def _blocked(workspace) -> dict:
    """The windows the workspace or the instance has nothing left in, and when each comes free.

    With tokens left in a bought pack the workspace's own share stops nobody."""
    blocked = {}
    sources = [quota.usage(workspace, instance=True)]
    if not packs.usable(workspace).exists():
        sources.append(quota.usage(workspace))
    for figures in sources:
        for window, row in figures.items():
            if row["remaining"] == 0:
                blocked[window] = row["resets_at"]
    return blocked


class WorkspaceAIUsageEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = ai_features_rejection(workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        body = {
            "can_manage": _may_manage(request.user, workspace),
            "me": quota.usage(workspace, user=request.user),
            "blocked": _blocked(workspace),
        }
        buys = can_change_workspace_plan(request.user, workspace)
        if buys or body["can_manage"]:
            owned = AIPackPurchase.objects.filter(workspace=workspace).order_by("-created_at")[:50]
            body["packs"] = [packs.as_dict(row) for row in owned]
        if buys:
            wallet_balance = money.wallet_balance(workspace)
            body["shop"] = {
                "balance_toman": wallet_balance,
                "packs": [
                    {
                        "id": str(pack.pk),
                        "name": pack.name,
                        "tokens": pack.tokens,
                        "price_toman": pack.price_toman,
                        "valid_days": pack.valid_days,
                        "starts": pack.starts,
                        "consume": pack.consume,
                        "windows": pack.windows,
                        "member_cap_applies": pack.member_cap_applies,
                        "monthly_limit": pack.monthly_limit,
                    }
                    for pack in packs.on_sale(workspace)
                ],
            }
        if body["can_manage"]:
            spent = quota.spent_by("user_id", AIUsage.objects.filter(workspace=workspace))
            caps = {row.member_id: row for row in AIMemberQuota.objects.filter(workspace=workspace)}
            none = dict.fromkeys(quota.WINDOWS, 0)
            members = WorkspaceMember.objects.filter(
                workspace=workspace, is_active=True, member__is_bot=False
            ).select_related("member")
            body["workspace"] = quota.usage(workspace)
            body["default_cap"] = quota.as_tokens(caps.get(None))
            body["members"] = [
                {
                    "id": str(row.member_id),
                    "name": row.member.display_name,
                    "cap": quota.as_tokens(caps.get(row.member_id)),
                    "used": spent.get(row.member_id, none),
                }
                for row in members.order_by("member__display_name")
            ]
        return Response(body)


class WorkspaceAIQuotaEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def put(self, request, slug):
        """Sets one member's cap, or everyone's when ``member`` is null. All null removes it."""
        workspace = Workspace.objects.get(slug=slug)
        if not _may_manage(request.user, workspace):
            return Response({"error": "You may not manage the AI quota"}, status=status.HTTP_403_FORBIDDEN)
        member = request.data.get("member")
        try:
            values = quota.token_fields(request.data)
            if (
                member
                and not WorkspaceMember.objects.filter(workspace=workspace, member_id=member, is_active=True).exists()
            ):
                raise ValueError("That person is not a member of this workspace")
        except (ValueError, ValidationError) as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)

        if all(value is None for value in values.values()):
            AIMemberQuota.objects.filter(workspace=workspace, member_id=member).delete()
        else:
            AIMemberQuota.objects.update_or_create(workspace=workspace, member_id=member, defaults=values)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceAIPackBuyEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, pk):
        """``request_id`` is the buyer's own: sending it again never charges twice."""
        workspace = Workspace.objects.get(slug=slug)
        if not can_change_workspace_plan(request.user, workspace):
            return Response({"error": PLAN_CHANGE_REFUSED}, status=status.HTTP_403_FORBIDDEN)
        request_id = request.data.get("request_id")
        if not isinstance(request_id, str) or not 8 <= len(request_id) <= 64:
            return Response({"error": "request_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        pack = AITokenPack.objects.filter(pk=pk).first()
        if pack is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            bought = packs.buy(
                workspace, pack, request.user, request_id, before_plan=request.data.get("before_plan") is True
            )
        except packs.PurchaseRefused as refused:
            return Response(refused.body(), status=status.HTTP_400_BAD_REQUEST)
        return Response(packs.as_dict(bought), status=status.HTTP_201_CREATED)


class WorkspaceAIPurchaseEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, pk):
        """Whether a pack that lets its buyer choose is spent before the plan's share."""
        workspace = Workspace.objects.get(slug=slug)
        if not can_change_workspace_plan(request.user, workspace):
            return Response({"error": PLAN_CHANGE_REFUSED}, status=status.HTTP_403_FORBIDDEN)
        row = AIPackPurchase.objects.filter(workspace=workspace, pk=pk, buyer_chooses=True).first()
        if row is None or not isinstance(request.data.get("before_plan"), bool):
            return Response({"error": "This cannot be changed"}, status=status.HTTP_400_BAD_REQUEST)
        row.before_plan = request.data["before_plan"]
        row.save(update_fields=["before_plan", "updated_at"])
        return Response(packs.as_dict(row))
