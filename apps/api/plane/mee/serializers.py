from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from plane.db.models import User, WorkspaceMember
from plane.db.models.workspace import Team
from plane.mee.models import Evaluation, Framework, Indicator, IndicatorTarget, MEPeriod
from plane.mee.services import resolve_target_assignee_ids, sync_target_evaluations
from plane.rbac.models import Role


def _workspace_member_ids(workspace):
    return set(
        str(uid)
        for uid in WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, deleted_at__isnull=True
        ).values_list("member_id", flat=True)
    )


class FrameworkSerializer(serializers.ModelSerializer):
    class Meta:
        model = Framework
        fields = ("id", "name", "description", "objective", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        workspace = self.context["workspace"]
        qs = Framework.objects.filter(workspace=workspace, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A framework with this name already exists.")
        return value


class IndicatorSerializer(serializers.ModelSerializer):
    framework_id = serializers.UUIDField(required=False, allow_null=True)
    framework_name = serializers.CharField(source="framework.name", read_only=True, allow_null=True)

    class Meta:
        model = Indicator
        fields = (
            "id",
            "framework_id",
            "framework_name",
            "code",
            "name",
            "description",
            "unit",
            "direction",
            "category",
            "weight",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_weight(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("Weight must be greater than 0.")
        return value

    def validate(self, attrs):
        workspace = self.context["workspace"]
        framework_id = attrs.get("framework_id", getattr(self.instance, "framework_id", None))
        if framework_id is not None:
            if not Framework.objects.filter(workspace=workspace, id=framework_id).exists():
                raise serializers.ValidationError({"framework_id": "Framework not found in this workspace."})
        code = (attrs.get("code", getattr(self.instance, "code", "")) or "").strip()
        if not code:
            raise serializers.ValidationError({"code": "Code is required."})
        qs = Indicator.objects.filter(workspace=workspace, code__iexact=code)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"code": "An indicator with this code already exists."})
        attrs["code"] = code
        return attrs


class MEPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = MEPeriod
        fields = (
            "id",
            "name",
            "description",
            "cadence",
            "start_date",
            "end_date",
            "due_date",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        workspace = self.context["workspace"]
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "end_date must be on or after start_date."})
        name = (attrs.get("name", getattr(self.instance, "name", "")) or "").strip()
        if not name:
            raise serializers.ValidationError({"name": "Name is required."})
        qs = MEPeriod.objects.filter(workspace=workspace, name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"name": "A period with this name already exists."})
        attrs["name"] = name
        return attrs


class TargetSerializer(serializers.ModelSerializer):
    indicator_id = serializers.UUIDField()
    period_id = serializers.UUIDField()
    assignee_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, write_only=True
    )
    assignee_role_id = serializers.UUIDField(required=False, allow_null=True, write_only=True)
    assignee_team_id = serializers.UUIDField(required=False, allow_null=True, write_only=True)
    indicator_details = serializers.SerializerMethodField()
    period_details = serializers.SerializerMethodField()
    assignees = serializers.SerializerMethodField()
    assignee_role = serializers.SerializerMethodField()
    assignee_team = serializers.SerializerMethodField()

    class Meta:
        model = IndicatorTarget
        fields = (
            "id",
            "indicator_id",
            "indicator_details",
            "period_id",
            "period_details",
            "target_value",
            "target_text",
            "weight",
            "notes",
            "assignee_ids",
            "assignee_role_id",
            "assignee_team_id",
            "assignees",
            "assignee_role",
            "assignee_team",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_indicator_details(self, obj):
        return {
            "id": str(obj.indicator.id),
            "code": obj.indicator.code,
            "name": obj.indicator.name,
            "unit": obj.indicator.unit,
            "direction": obj.indicator.direction,
        }

    def get_period_details(self, obj):
        return {
            "id": str(obj.period.id),
            "name": obj.period.name,
            "cadence": obj.period.cadence,
            "start_date": obj.period.start_date.isoformat(),
            "end_date": obj.period.end_date.isoformat(),
            "status": obj.period.status,
        }

    def get_assignees(self, obj):
        return [
            {"id": str(user.id), "email": user.email, "display_name": user.display_name}
            for user in obj.assignees.all()
        ]

    def get_assignee_role(self, obj):
        return {"id": str(obj.assignee_role.id), "name": obj.assignee_role.name} if obj.assignee_role else None

    def get_assignee_team(self, obj):
        return {"id": str(obj.assignee_team.id), "name": obj.assignee_team.name} if obj.assignee_team else None

    def validate_weight(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("Weight must be greater than 0.")
        return value

    def validate(self, attrs):
        workspace = self.context["workspace"]
        indicator_id = attrs.get("indicator_id", getattr(self.instance, "indicator_id", None))
        period_id = attrs.get("period_id", getattr(self.instance, "period_id", None))
        indicator = Indicator.objects.filter(workspace=workspace, id=indicator_id).first()
        if indicator is None:
            raise serializers.ValidationError({"indicator_id": "Indicator not found in this workspace."})
        period = MEPeriod.objects.filter(workspace=workspace, id=period_id).first()
        if period is None:
            raise serializers.ValidationError({"period_id": "Period not found in this workspace."})

        qs = IndicatorTarget.objects.filter(indicator=indicator, period=period)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"indicator_id": "A target already exists for this indicator and period."})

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

        if indicator.unit == "text":
            if not (attrs.get("target_text", getattr(self.instance, "target_text", "")) or "").strip():
                raise serializers.ValidationError({"target_text": "target_text is required for text indicators."})
        else:
            if attrs.get("target_value", getattr(self.instance, "target_value", None)) is None:
                raise serializers.ValidationError({"target_value": "target_value is required for this indicator."})

        # Validate that the resolved assignee set will not be empty.
        assignee_ids = attrs.get("assignee_ids", getattr(self.instance, "assignees", None))
        if self.instance is None:
            resolved = set(attrs.get("assignee_ids") or [])
            if attrs.get("assignee_role_id"):
                from plane.rbac.models import RoleAssignment

                resolved.update(
                    RoleAssignment.objects.filter(
                        workspace=workspace, role_id=attrs["assignee_role_id"], is_active=True
                    ).values_list("user_id", flat=True)
                )
            if attrs.get("assignee_team_id"):
                from plane.rbac.models import TeamMembership

                resolved.update(
                    TeamMembership.objects.filter(
                        workspace=workspace, team_id=attrs["assignee_team_id"], is_active=True
                    ).values_list("member_id", flat=True)
                )
            if not resolved:
                raise serializers.ValidationError(
                    "At least one responsible user, role or team with members is required."
                )
        return attrs

    def _pop_relations(self, validated_data):
        assignee_ids = validated_data.pop("assignee_ids", None)
        assignee_role_id = validated_data.pop("assignee_role_id", serializers.empty)
        assignee_team_id = validated_data.pop("assignee_team_id", serializers.empty)
        return assignee_ids, assignee_role_id, assignee_team_id

    def _apply_relations(self, target, assignee_ids, assignee_role_id, assignee_team_id):
        if assignee_ids is not None:
            target.assignees.set(list(User.objects.filter(id__in=assignee_ids)))
        if assignee_role_id is not serializers.empty:
            target.assignee_role_id = assignee_role_id
        if assignee_team_id is not serializers.empty:
            target.assignee_team_id = assignee_team_id
        if assignee_role_id is not serializers.empty or assignee_team_id is not serializers.empty:
            target.save(update_fields=["assignee_role", "assignee_team", "updated_at"])
        sync_target_evaluations(target)
        return target

    @transaction.atomic
    def create(self, validated_data):
        assignee_ids, assignee_role_id, assignee_team_id = self._pop_relations(validated_data)
        validated_data["workspace"] = self.context["workspace"]
        target = IndicatorTarget.objects.create(**validated_data)
        return self._apply_relations(target, assignee_ids, assignee_role_id, assignee_team_id)

    @transaction.atomic
    def update(self, instance, validated_data):
        assignee_ids, assignee_role_id, assignee_team_id = self._pop_relations(validated_data)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return self._apply_relations(instance, assignee_ids, assignee_role_id, assignee_team_id)


class EvaluationSerializer(serializers.ModelSerializer):
    indicator_details = serializers.SerializerMethodField()
    period_details = serializers.SerializerMethodField()
    responsible_details = serializers.SerializerMethodField()
    target_details = serializers.SerializerMethodField()
    submitted_by_details = serializers.SerializerMethodField()
    reviewed_by_details = serializers.SerializerMethodField()

    class Meta:
        model = Evaluation
        fields = (
            "id",
            "target",
            "indicator",
            "indicator_details",
            "period",
            "period_details",
            "responsible",
            "responsible_details",
            "target_details",
            "status",
            "actual_value",
            "actual_text",
            "achievement_percent",
            "weighted_score",
            "notes",
            "evidence_url",
            "submitted_by_details",
            "submitted_at",
            "reviewed_by_details",
            "reviewed_at",
            "review_notes",
            "created_at",
            "updated_at",
        )

    def get_indicator_details(self, obj):
        return {
            "id": str(obj.indicator.id),
            "code": obj.indicator.code,
            "name": obj.indicator.name,
            "unit": obj.indicator.unit,
            "direction": obj.indicator.direction,
            "weight": float(obj.indicator.weight),
            "framework_id": str(obj.indicator.framework_id) if obj.indicator.framework_id else None,
        }

    def get_period_details(self, obj):
        return {
            "id": str(obj.period.id),
            "name": obj.period.name,
            "cadence": obj.period.cadence,
            "start_date": obj.period.start_date.isoformat(),
            "end_date": obj.period.end_date.isoformat(),
            "status": obj.period.status,
        }

    def get_responsible_details(self, obj):
        return {
            "id": str(obj.responsible.id),
            "email": obj.responsible.email,
            "display_name": obj.responsible.display_name,
        }

    def get_target_details(self, obj):
        return {
            "id": str(obj.target.id),
            "target_value": float(obj.target.target_value) if obj.target.target_value is not None else None,
            "target_text": obj.target.target_text,
            "weight": float(obj.target.weight),
        }

    def get_submitted_by_details(self, obj):
        if not obj.submitted_by_id:
            return None
        return {"id": str(obj.submitted_by.id), "display_name": obj.submitted_by.display_name}

    def get_reviewed_by_details(self, obj):
        if not obj.reviewed_by_id:
            return None
        return {"id": str(obj.reviewed_by.id), "display_name": obj.reviewed_by.display_name}
