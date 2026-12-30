# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import Project, WorkItemTemplate, WorkItemTemplateStep, WorkspaceMember
from plane.db.models.work_item_template import PRIORITY_CHOICES
from plane.utils.content_validator import validate_html_content

from .base import BaseSerializer
from .team import UniqueNameMixin

MAX_STEPS = 50
# Ten working years: far more than any real plan, small enough to keep the date arithmetic sane.
MAX_DAYS = 2600


class WorkItemTemplateStepSerializer(serializers.ModelSerializer):
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=PRIORITY_CHOICES, required=False, default="none")
    start_offset_days = serializers.IntegerField(min_value=0, max_value=MAX_DAYS)
    duration_days = serializers.IntegerField(min_value=1, max_value=MAX_DAYS)

    class Meta:
        model = WorkItemTemplateStep
        fields = ["id", "name", "description_html", "assignee_id", "priority", "start_offset_days", "duration_days"]
        read_only_fields = ["id"]

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_description_html(self, value):
        if not value:
            return "<p></p>"
        is_valid, _, sanitized = validate_html_content(value)
        if not is_valid:
            raise serializers.ValidationError("html content is not valid")
        return sanitized if sanitized is not None else value


class WorkItemTemplateSerializer(UniqueNameMixin, BaseSerializer):
    steps = WorkItemTemplateStepSerializer(many=True)
    default_project_id = serializers.UUIDField(required=False, allow_null=True)
    total_days = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = WorkItemTemplate
        fields = [
            "id",
            "name",
            "description",
            "default_project_id",
            "link_sequence",
            "is_active",
            "sort_order",
            "steps",
            "total_days",
            "can_edit",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_by"]

    def get_total_days(self, template):
        """Working days from day 0 to the end of the last step."""
        return max((step.start_offset_days + step.duration_days for step in template.steps.all()), default=0)

    def get_can_edit(self, template):
        user = self.context.get("user")
        if user is None:
            return False
        return template.created_by_id == user.id or bool(self.context.get("is_workspace_admin"))

    def validate_name(self, name):
        name = (name or "").strip()
        if not name:
            raise serializers.ValidationError("This field may not be blank.")
        return self._check_name(WorkItemTemplate.objects.filter(workspace_id=self.context["workspace_id"]), name)

    def validate_default_project_id(self, value):
        if value is None:
            return None
        if not Project.objects.filter(
            pk=value, workspace_id=self.context["workspace_id"], archived_at__isnull=True
        ).exists():
            raise serializers.ValidationError("Project is not valid")
        return value

    def validate_steps(self, steps):
        if not steps:
            raise serializers.ValidationError("A template needs at least one step.")
        if len(steps) > MAX_STEPS:
            raise serializers.ValidationError(f"A template has at most {MAX_STEPS} steps.")
        assignees = {step["assignee_id"] for step in steps if step.get("assignee_id")}
        known = set(
            WorkspaceMember.objects.filter(
                workspace_id=self.context["workspace_id"], member_id__in=assignees, is_active=True
            ).values_list("member_id", flat=True)
        )
        if assignees - known:
            raise serializers.ValidationError("Assignees must be members of the workspace.")
        return steps

    def _save_steps(self, template, steps):
        # Steps are replaced as a whole; old rows go for good, applications keep only the index.
        WorkItemTemplateStep.all_objects.filter(template=template).delete()
        WorkItemTemplateStep.objects.bulk_create(
            [
                WorkItemTemplateStep(
                    template=template,
                    sort_order=(index + 1) * 1000,
                    created_by_id=template.updated_by_id or template.created_by_id,
                    **step,
                )
                for index, step in enumerate(steps)
            ]
        )

    def create(self, validated_data):
        steps = validated_data.pop("steps")
        with transaction.atomic():
            template = WorkItemTemplate.objects.create(**validated_data)
            self._save_steps(template, steps)
        return template

    def update(self, instance, validated_data):
        steps = validated_data.pop("steps", None)
        with transaction.atomic():
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save()
            if steps is not None:
                self._save_steps(instance, steps)
        return instance
