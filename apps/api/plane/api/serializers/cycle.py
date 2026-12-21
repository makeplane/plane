# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
import pytz
from rest_framework import serializers

from plane.utils.date_range import validate_range

# Module imports
from .base import BaseSerializer
from plane.db.models import Cycle, CycleIssue, Project, ProjectMember, User
from plane.utils.timezone_converter import convert_to_utc


# Well inside the range where ranks stay distinct after adding or subtracting 10000
MAX_SORT_ORDER = 1e9


class CycleCreateSerializer(BaseSerializer):
    """
    Serializer for creating cycles with timezone handling and date validation.

    Manages cycle creation including project timezone conversion, date range validation,
    and UTC normalization for time-bound iteration planning and sprint management.
    """

    owned_by = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        required=False,
        allow_null=True,
        help_text="User who owns the cycle. If not provided, defaults to the current user.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        project = self.context.get("project")
        if project and project.timezone:
            project_timezone = pytz.timezone(project.timezone)
            self.fields["start_date"].timezone = project_timezone
            self.fields["end_date"].timezone = project_timezone

    class Meta:
        model = Cycle
        fields = [
            "name",
            "description",
            "start_date",
            "end_date",
            "owned_by",
            "external_source",
            "external_id",
            "timezone",
        ]
        read_only_fields = [
            "id",
            "workspace",
            "project",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "deleted_at",
        ]

    def validate(self, data):
        project_id = (
            self.context.get("project_id")
            or self.initial_data.get("project_id")
            or (self.instance.project_id if self.instance and hasattr(self.instance, "project_id") else None)
        )

        if not project_id:
            raise serializers.ValidationError("Project ID is required")

        project = Project.objects.filter(id=project_id).first()
        if not project:
            raise serializers.ValidationError("Project not found")
        if not project.cycle_view:
            raise serializers.ValidationError("Cycles are not enabled for this project")
        if (
            data.get("start_date", None) is not None
            and data.get("end_date", None) is not None
            and data.get("start_date", None) > data.get("end_date", None)
        ):
            raise serializers.ValidationError("Start date cannot exceed end date")
        validate_range(data, self.instance, "start_date", "end_date")

        if data.get("start_date", None) is not None and data.get("end_date", None) is not None:
            data["start_date"] = convert_to_utc(
                date=str(data.get("start_date").date()),
                project_id=project_id,
                is_start_date=True,
            )
            data["end_date"] = convert_to_utc(
                date=str(data.get("end_date", None).date()),
                project_id=project_id,
            )

        # The owner is expanded into user details on read, so only an active member of this project can be named
        owned_by = data.get("owned_by")
        if (
            owned_by
            and not ProjectMember.objects.filter(project_id=project_id, member_id=owned_by.id, is_active=True).exists()
        ):
            raise serializers.ValidationError({"owned_by": "The owner must be an active member of this project."})

        # Create, or an explicit null on update, assigns the requester; an update that omits it keeps the owner.
        if not data.get("owned_by") and (self.instance is None or "owned_by" in data):
            data["owned_by"] = self.context["request"].user

        return data


class CycleUpdateSerializer(CycleCreateSerializer):
    """
    Serializer for updating cycles with enhanced ownership management.

    Extends cycle creation with update-specific features including ownership
    assignment and modification tracking for cycle lifecycle management.
    """

    class Meta(CycleCreateSerializer.Meta):
        model = Cycle
        fields = CycleCreateSerializer.Meta.fields + [
            "owned_by",
            "sort_order",
        ]

    def validate_sort_order(self, value):
        # New cycles are ranked 10000 below the lowest rank, which float rounding loses for huge values
        if abs(value) > MAX_SORT_ORDER:
            raise serializers.ValidationError("sort_order is out of range.")
        return value


class HideProgressSnapshotMixin:
    """Leaves out the progress snapshot of cycles the view annotated with ``hide_progress_snapshot``,
    for a guest without guest_view_all_features: the snapshot covers every work item."""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if getattr(instance, "hide_progress_snapshot", False) and "progress_snapshot" in data:
            data["progress_snapshot"] = {}
        return data


class CycleSerializer(HideProgressSnapshotMixin, BaseSerializer):
    """
    Cycle serializer with comprehensive project metrics and time tracking.

    Provides cycle details including work item counts by status, progress estimates,
    and time-bound iteration data for project management and sprint planning.
    """

    total_issues = serializers.IntegerField(read_only=True)
    cancelled_issues = serializers.IntegerField(read_only=True)
    completed_issues = serializers.IntegerField(read_only=True)
    started_issues = serializers.IntegerField(read_only=True)
    unstarted_issues = serializers.IntegerField(read_only=True)
    backlog_issues = serializers.IntegerField(read_only=True)
    total_estimates = serializers.FloatField(read_only=True)
    completed_estimates = serializers.FloatField(read_only=True)
    started_estimates = serializers.FloatField(read_only=True)

    class Meta:
        model = Cycle
        fields = "__all__"
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
            "workspace",
            "project",
            "owned_by",
            "deleted_at",
        ]


class CycleIssueSerializer(BaseSerializer):
    """
    Serializer for cycle-issue relationships with sub-issue counting.

    Manages the association between cycles and work items, including
    hierarchical issue tracking for nested work item structures.
    """

    sub_issues_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = CycleIssue
        fields = "__all__"
        read_only_fields = ["workspace", "project", "cycle"]


class CycleLiteSerializer(HideProgressSnapshotMixin, BaseSerializer):
    """
    Lightweight cycle serializer for minimal data transfer.

    Provides essential cycle information without computed metrics,
    optimized for list views and reference lookups.
    """

    class Meta:
        model = Cycle
        fields = "__all__"


class CycleIssueRequestSerializer(serializers.Serializer):
    """
    Serializer for bulk work item assignment to cycles.

    Validates work item ID lists for batch operations including
    cycle assignment and sprint planning workflows.
    """

    issues = serializers.ListField(child=serializers.UUIDField(), help_text="List of issue IDs to add to the cycle")


class TransferCycleIssueRequestSerializer(serializers.Serializer):
    """
    Serializer for transferring work items between cycles.

    Handles work item migration between cycles including validation
    and relationship updates for sprint reallocation workflows.
    """

    new_cycle_id = serializers.UUIDField(help_text="ID of the target cycle to transfer issues to")
