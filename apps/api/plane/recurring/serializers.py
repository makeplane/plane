from django.db import IntegrityError, transaction
from rest_framework import serializers

from plane.db.models import Project, User, WorkspaceMember
from plane.db.models.workspace import Team
from plane.rbac.models import Role, TeamMembership
from plane.recurring.models import Cadence, TodoItem, TodoPeriod, TodoTemplate, TodoTemplateItem
from plane.recurring.services import calculate_progress


def _workspace_member_ids(workspace):
    return set(
        str(user_id)
        for user_id in WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, deleted_at__isnull=True
        ).values_list("member_id", flat=True)
    )


class TodoTemplateItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = TodoTemplateItem
        fields = ("id", "title", "description", "sort_order", "is_required")
        read_only_fields = ("id",)


class TodoTemplateSerializer(serializers.ModelSerializer):
    items = TodoTemplateItemSerializer(many=True)
    assignee_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, write_only=True
    )
    assignee_role_id = serializers.UUIDField(required=False, allow_null=True, write_only=True)
    assignee_team_id = serializers.UUIDField(required=False, allow_null=True, write_only=True)
    assignees = serializers.SerializerMethodField(read_only=True)
    assignee_role = serializers.SerializerMethodField(read_only=True)
    assignee_team = serializers.SerializerMethodField(read_only=True)
    project_id = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model = TodoTemplate
        fields = (
            "id",
            "name",
            "description",
            "cadence",
            "interval",
            "start_date",
            "end_date",
            "due_date_offset_days",
            "priority",
            "is_active",
            "project_id",
            "assignee_ids",
            "assignee_role_id",
            "assignee_team_id",
            "assignees",
            "assignee_role",
            "assignee_team",
            "items",
            "last_generated_end",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "last_generated_end", "created_at", "updated_at")

    def get_assignees(self, obj):
        return [
            {"id": str(user.id), "email": user.email, "display_name": user.display_name}
            for user in obj.assignees.all()
        ]

    def get_assignee_role(self, obj):
        return {"id": str(obj.assignee_role.id), "name": obj.assignee_role.name} if obj.assignee_role else None

    def get_assignee_team(self, obj):
        return {"id": str(obj.assignee_team.id), "name": obj.assignee_team.name} if obj.assignee_team else None

    def validate_interval(self, value):
        if value is None or value < 1:
            raise serializers.ValidationError("Interval must be at least 1.")
        return value

    def validate_cadence(self, value):
        if value not in Cadence.values:
            raise serializers.ValidationError("Invalid cadence.")
        return value

    def validate(self, attrs):
        workspace = self.context["workspace"]
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "end_date must be on or after start_date."})

        project_id = attrs.get("project_id", getattr(self.instance, "project_id", None))
        if project_id:
            if not Project.objects.filter(workspace=workspace, id=project_id).exists():
                raise serializers.ValidationError({"project_id": "Project not found in this workspace."})

        if "assignee_ids" in attrs:
            member_ids = _workspace_member_ids(workspace)
            invalid = [str(uid) for uid in attrs["assignee_ids"] if str(uid) not in member_ids]
            if invalid:
                raise serializers.ValidationError({"assignee_ids": f"Not workspace members: {', '.join(invalid)}"})

        if attrs.get("assignee_role_id") is not None:
            if not Role.objects.filter(workspace=workspace, id=attrs["assignee_role_id"]).exists():
                raise serializers.ValidationError({"assignee_role_id": "Role not found in this workspace."})
        if attrs.get("assignee_team_id") is not None:
            if not Team.objects.filter(workspace=workspace, id=attrs["assignee_team_id"]).exists():
                raise serializers.ValidationError({"assignee_team_id": "Team not found in this workspace."})

        name = attrs.get("name", getattr(self.instance, "name", None))
        if name:
            qs = TodoTemplate.objects.filter(workspace=workspace, name__iexact=name.strip())
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError({"name": "A todo template with this name already exists."})

        items = attrs.get("items")
        if self.instance is None and not items:
            raise serializers.ValidationError({"items": "At least one todo item is required."})
        if items is not None:
            if not isinstance(items, list):
                raise serializers.ValidationError({"items": "items must be a list."})
            for item in items:
                if not (item.get("title") or "").strip():
                    raise serializers.ValidationError({"items": "Each todo item needs a title."})
        return attrs

    def _pop_relations(self, validated_data):
        assignee_ids = validated_data.pop("assignee_ids", None)
        assignee_role_id = validated_data.pop("assignee_role_id", serializers.empty)
        assignee_team_id = validated_data.pop("assignee_team_id", serializers.empty)
        items = validated_data.pop("items", None)
        return assignee_ids, assignee_role_id, assignee_team_id, items

    def _apply_relations(self, template, assignee_ids, assignee_role_id, assignee_team_id, items):
        if assignee_ids is not None:
            users = list(User.objects.filter(id__in=assignee_ids))
            template.assignees.set(users)
        if assignee_role_id is not serializers.empty:
            template.assignee_role_id = assignee_role_id
        if assignee_team_id is not serializers.empty:
            template.assignee_team_id = assignee_team_id
        if assignee_role_id is not serializers.empty or assignee_team_id is not serializers.empty:
            template.save(update_fields=["assignee_role", "assignee_team", "updated_at"])

        if items is not None:
            TodoTemplateItem.all_objects.filter(template=template).delete()
            for index, item in enumerate(items):
                TodoTemplateItem.objects.create(
                    template=template,
                    title=item["title"].strip(),
                    description=item.get("description", ""),
                    sort_order=item.get("sort_order", (index + 1) * 1000),
                    is_required=item.get("is_required", True),
                )
        return template

    @transaction.atomic
    def create(self, validated_data):
        assignee_ids, assignee_role_id, assignee_team_id, items = self._pop_relations(validated_data)
        validated_data["workspace"] = self.context["workspace"]
        template = TodoTemplate.objects.create(**validated_data)
        return self._apply_relations(template, assignee_ids, assignee_role_id, assignee_team_id, items)

    @transaction.atomic
    def update(self, instance, validated_data):
        assignee_ids, assignee_role_id, assignee_team_id, items = self._pop_relations(validated_data)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return self._apply_relations(instance, assignee_ids, assignee_role_id, assignee_team_id, items)


class TodoItemSerializer(serializers.ModelSerializer):
    completed_by = serializers.SerializerMethodField()

    class Meta:
        model = TodoItem
        fields = (
            "id",
            "title",
            "description",
            "sort_order",
            "is_required",
            "is_completed",
            "completed_at",
            "completed_by",
            "notes",
        )

    def get_completed_by(self, obj):
        if not obj.completed_by_id:
            return None
        return {"id": str(obj.completed_by.id), "display_name": obj.completed_by.display_name}


class TodoPeriodSerializer(serializers.ModelSerializer):
    items = TodoItemSerializer(many=True, read_only=True)
    progress = serializers.SerializerMethodField()
    assignee_details = serializers.SerializerMethodField()
    template_name = serializers.CharField(source="template.name", read_only=True, allow_null=True)

    class Meta:
        model = TodoPeriod
        fields = (
            "id",
            "template",
            "template_name",
            "assignee",
            "assignee_details",
            "project",
            "name",
            "cadence",
            "period_start",
            "period_end",
            "due_date",
            "status",
            "completed_at",
            "progress",
            "items",
            "created_at",
            "updated_at",
        )

    def get_progress(self, obj):
        return calculate_progress(obj)

    def get_assignee_details(self, obj):
        return {
            "id": str(obj.assignee.id),
            "email": obj.assignee.email,
            "display_name": obj.assignee.display_name,
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        items = list(instance.items.all())
        data["progress"] = calculate_progress(instance)
        data["items"] = TodoItemSerializer(items, many=True).data
        return data
