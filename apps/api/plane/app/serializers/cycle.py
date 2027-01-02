# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

from plane.utils.date_range import validate_range

# Module imports
from .base import BaseSerializer
from .issue import IssueStateSerializer
from plane.db.models import Cycle, CycleIssue, CycleUserProperties
from plane.utils.timezone_converter import convert_to_utc


class CycleWriteSerializer(BaseSerializer):
    def validate(self, data):
        if "start_date" not in data and "end_date" not in data:
            return data

        if data.get("start_date") is not None and data.get("end_date") is not None:
            if data["start_date"] > data["end_date"]:
                raise serializers.ValidationError("Start date cannot exceed end date")
        validate_range(data, self.instance, "start_date", "end_date")
        project_id = self.context["project_id"]
        for field in ("start_date", "end_date"):
            if data.get(field) is not None:
                data[field] = convert_to_utc(
                    date=str(data[field].date()), project_id=project_id, is_start_date=field == "start_date"
                )

        start = data.get("start_date", getattr(self.instance, "start_date", None))
        end = data.get("end_date", getattr(self.instance, "end_date", None))
        if start is None or end is None:
            return data
        if start > end:
            raise serializers.ValidationError("Start date cannot exceed end date")

        conflicts = Cycle.objects.filter(project_id=project_id, start_date__lte=end, end_date__gte=start)
        if self.instance is not None:
            conflicts = conflicts.exclude(pk=self.instance.pk)
        if conflicts.exists():
            raise serializers.ValidationError("Another cycle already exists on the selected dates.")
        return data

    class Meta:
        model = Cycle
        fields = "__all__"
        # Audit fields are set server-side by BaseModel.save().
        read_only_fields = [
            "workspace",
            "project",
            "owned_by",
            "archived_at",
            "created_by",
            "updated_by",
            # Deleting a cycle is admin / creator only, and the snapshot is computed server-side
            "deleted_at",
            "progress_snapshot",
        ]


class CycleSerializer(BaseSerializer):
    # favorite
    is_favorite = serializers.BooleanField(read_only=True)
    total_issues = serializers.IntegerField(read_only=True)
    # state group wise distribution
    cancelled_issues = serializers.IntegerField(read_only=True)
    completed_issues = serializers.IntegerField(read_only=True)
    started_issues = serializers.IntegerField(read_only=True)
    unstarted_issues = serializers.IntegerField(read_only=True)
    backlog_issues = serializers.IntegerField(read_only=True)

    # active | draft | upcoming | completed
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Cycle
        fields = [
            # necessary fields
            "id",
            "workspace_id",
            "project_id",
            # model fields
            "name",
            "description",
            "start_date",
            "end_date",
            "owned_by_id",
            "view_props",
            "sort_order",
            "external_source",
            "external_id",
            "progress_snapshot",
            "logo_props",
            # meta fields
            "is_favorite",
            "total_issues",
            "cancelled_issues",
            "completed_issues",
            "started_issues",
            "unstarted_issues",
            "backlog_issues",
            "status",
        ]
        read_only_fields = fields


class CycleIssueSerializer(BaseSerializer):
    issue_detail = IssueStateSerializer(read_only=True, source="issue")
    sub_issues_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = CycleIssue
        fields = "__all__"
        read_only_fields = ["workspace", "project", "cycle"]


class CycleUserPropertiesSerializer(BaseSerializer):
    class Meta:
        model = CycleUserProperties
        fields = "__all__"
        read_only_fields = ["workspace", "project", "cycle", "user"]
