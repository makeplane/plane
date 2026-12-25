# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin's side of the token quota: capacity, defaults, one workspace's own
figure, and what is being used."""

# Python imports
import zoneinfo

# Django imports
from django.db.models import Count, Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.ai import quota
from plane.db.models import AIUsage, AIWorkspaceQuota, Workspace

from .base import BaseAPIView

SHOWN = 100


def _refused(message: str) -> Response:
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def _settings(config) -> dict:
    return {
        **{f"capacity_{w}": getattr(config, f"capacity_{w}") for w in quota.WINDOWS},
        **{f"default_{w}": getattr(config, f"default_{w}") for w in quota.WINDOWS},
        "timezone": config.timezone,
        "week_start": config.week_start,
    }


class AIQuotaEndpoint(BaseAPIView):
    def get(self, request):
        config = quota.quota_settings()
        spent = quota.spent_by("workspace_id", config=config)
        own = {row.workspace_id: row for row in AIWorkspaceQuota.objects.all()}

        search = request.query_params.get("q", "").strip()
        if search:
            found = Workspace.objects.filter(Q(name__icontains=search) | Q(slug__icontains=search))[:SHOWN]
        else:
            # the busiest first, then those given their own figure
            busiest = sorted(spent, key=lambda key: spent[key]["weekly"], reverse=True)
            found = Workspace.objects.filter(pk__in=(busiest + [key for key in own if key not in spent])[:SHOWN])
        none = dict.fromkeys(quota.WINDOWS, 0)
        workspaces = sorted(
            (
                {
                    "id": str(workspace.pk),
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "own": quota.as_tokens(own.get(workspace.pk)),
                    "limits": quota.workspace_limits(workspace, config),
                    "used": spent.get(workspace.pk, none),
                }
                for workspace in found
            ),
            key=lambda row: row["used"]["weekly"],
            reverse=True,
        )

        by_model = quota.spent_by("model__model_id", config=config)
        return Response(
            {
                "settings": _settings(config),
                "usage": quota.usage(None, instance=True),
                "models": [{"model_id": key or "?", "used": used} for key, used in by_model.items()],
                "unsettled": AIUsage.objects.filter(state=AIUsage.State.RESERVED).aggregate(count=Count("id"))["count"],
                "workspaces": workspaces,
            }
        )

    def patch(self, request):
        config = quota.quota_settings()
        for field in [f"capacity_{w}" for w in quota.WINDOWS] + [f"default_{w}" for w in quota.WINDOWS]:
            if field not in request.data:
                continue
            value = request.data[field]
            if value is None and field.startswith("capacity_"):
                setattr(config, field, None)
            elif type(value) is int and 0 <= value <= quota.MAX_TOKENS:
                setattr(config, field, value)
            else:
                return _refused(f"{field} must be a whole number")
        if "timezone" in request.data:
            if request.data["timezone"] not in zoneinfo.available_timezones():
                return _refused("Unknown time zone")
            config.timezone = request.data["timezone"]
        if "week_start" in request.data:
            day = request.data["week_start"]
            if type(day) is not int or not 0 <= day <= 6:
                return _refused("week_start must be from 0 (Monday) to 6")
            config.week_start = day
        config.save()
        quota.forget_counters()
        return Response(_settings(config))


class AIWorkspaceQuotaEndpoint(BaseAPIView):
    def put(self, request, pk):
        workspace = Workspace.objects.filter(pk=pk).first()
        if workspace is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            values = quota.token_fields(request.data)
        except ValueError as error:
            return _refused(str(error))
        if all(value is None for value in values.values()):
            AIWorkspaceQuota.objects.filter(workspace=workspace).delete()
        else:
            AIWorkspaceQuota.objects.update_or_create(workspace=workspace, defaults=values)
        return Response(status=status.HTTP_204_NO_CONTENT)
