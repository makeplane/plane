from django.db import transaction
from rest_framework import serializers

from plane.db.models import WorkspaceMember
from plane.db.models.workspace import Team
from plane.rbac.models import Permission, PermissionGroup, Role, RoleAssignment, TeamMembership


def _resolve_permissions(keys):
    keys = list(dict.fromkeys(keys or []))
    permissions = list(Permission.objects.filter(key__in=keys))
    found = {p.key for p in permissions}
    missing = [key for key in keys if key not in found]
    if missing:
        raise serializers.ValidationError({"permission_keys": f"Unknown permissions: {', '.join(missing)}"})
    return permissions


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ("id", "key", "name", "module", "description")


class PermissionGroupSerializer(serializers.ModelSerializer):
    permission_keys = serializers.ListField(
        child=serializers.CharField(), required=False, allow_empty=True, write_only=True
    )
    permissions = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = PermissionGroup
        fields = (
            "id",
            "name",
            "description",
            "is_template",
            "permission_keys",
            "permissions",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_permissions(self, obj):
        return sorted(p.key for p in obj.permissions.all())

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        workspace = self.context["workspace"]
        qs = PermissionGroup.objects.filter(workspace=workspace, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A permission group with this name already exists.")
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["permissions"] = sorted(p.key for p in instance.permissions.all())
        return data

    def create(self, validated_data):
        keys = validated_data.pop("permission_keys", [])
        permissions = _resolve_permissions(keys)
        group = PermissionGroup.objects.create(workspace=self.context["workspace"], **validated_data)
        group.permissions.set(permissions)
        return group

    def update(self, instance, validated_data):
        keys = validated_data.pop("permission_keys", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if keys is not None:
            instance.permissions.set(_resolve_permissions(keys))
        return instance


class RoleSerializer(serializers.ModelSerializer):
    permission_keys = serializers.ListField(
        child=serializers.CharField(), required=False, allow_empty=True, write_only=True
    )
    permission_group_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, write_only=True
    )
    permissions = serializers.SerializerMethodField(read_only=True)
    permission_groups = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Role
        fields = (
            "id",
            "name",
            "description",
            "color",
            "base_role",
            "is_default",
            "is_it_admin",
            "permission_keys",
            "permission_group_ids",
            "permissions",
            "permission_groups",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "is_default", "created_at", "updated_at")

    def validate_base_role(self, value):
        if value not in (5, 15, 20):
            raise serializers.ValidationError("base_role must be 5 (Guest), 15 (Member) or 20 (Admin).")
        return value

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        workspace = self.context["workspace"]
        qs = Role.objects.filter(workspace=workspace, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A role with this name already exists.")
        return value

    def get_permissions(self, obj):
        return sorted(obj.effective_permission_keys())

    def get_permission_groups(self, obj):
        return [
            {"id": str(group.id), "name": group.name, "permissions": sorted(p.key for p in group.permissions.all())}
            for group in obj.permission_groups.all()
        ]

    def _resolve_groups(self, ids):
        workspace = self.context["workspace"]
        if ids is None:
            return None
        ids = list(dict.fromkeys(ids))
        groups = list(PermissionGroup.objects.filter(workspace=workspace, id__in=ids))
        found = {str(group.id) for group in groups}
        missing = [str(group_id) for group_id in ids if str(group_id) not in found]
        if missing:
            raise serializers.ValidationError(
                {"permission_group_ids": f"Invalid permission group(s) for this workspace: {', '.join(missing)}"}
            )
        return groups

    def create(self, validated_data):
        keys = validated_data.pop("permission_keys", [])
        group_ids = validated_data.pop("permission_group_ids", [])
        permissions = _resolve_permissions(keys)
        groups = self._resolve_groups(group_ids) or []
        role = Role.objects.create(workspace=self.context["workspace"], **validated_data)
        role.permissions.set(permissions)
        role.permission_groups.set(groups)
        return role

    def update(self, instance, validated_data):
        keys = validated_data.pop("permission_keys", None)
        group_ids = validated_data.pop("permission_group_ids", None)
        groups = self._resolve_groups(group_ids) if group_ids is not None else None
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if keys is not None:
            instance.permissions.set(_resolve_permissions(keys))
        if groups is not None:
            instance.permission_groups.set(groups)
        return instance


class TeamMembershipSerializer(serializers.ModelSerializer):
    member_id = serializers.UUIDField(source="member.id", read_only=True)
    email = serializers.EmailField(source="member.email", read_only=True)
    display_name = serializers.CharField(source="member.display_name", read_only=True)
    role_id = serializers.UUIDField(source="role.id", allow_null=True, read_only=True)
    role_name = serializers.CharField(source="role.name", allow_null=True, read_only=True)

    class Meta:
        model = TeamMembership
        fields = ("id", "member_id", "email", "display_name", "role_id", "role_name", "is_lead")


class TeamSerializer(serializers.ModelSerializer):
    members = serializers.SerializerMethodField(read_only=True)
    member_entries = serializers.ListField(child=serializers.DictField(), required=False, write_only=True)

    class Meta:
        model = Team
        fields = (
            "id",
            "name",
            "description",
            "members",
            "member_entries",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_members(self, obj):
        memberships = obj.governance_memberships.filter(is_active=True).select_related("member", "role")
        return TeamMembershipSerializer(memberships, many=True).data

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        workspace = self.context["workspace"]
        qs = Team.objects.filter(workspace=workspace, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A team with this name already exists.")
        return value

    def _validate_members(self, entries):
        workspace = self.context["workspace"]
        cleaned = []
        seen = set()
        for entry in entries or []:
            member_id = entry.get("member_id")
            if not member_id:
                raise serializers.ValidationError({"member_entries": "Each member needs member_id."})
            if str(member_id) in seen:
                raise serializers.ValidationError({"member_entries": "Duplicate member in team."})
            seen.add(str(member_id))
            if not WorkspaceMember.objects.filter(
                workspace=workspace, member_id=member_id, is_active=True, deleted_at__isnull=True
            ).exists():
                raise serializers.ValidationError({"member_entries": f"User {member_id} is not a workspace member."})
            role = None
            role_id = entry.get("role_id")
            if role_id:
                role = Role.objects.filter(workspace=workspace, id=role_id).first()
                if role is None:
                    raise serializers.ValidationError({"member_entries": f"Invalid role for user {member_id}."})
            cleaned.append(
                {
                    "member_id": member_id,
                    "role": role,
                    "is_lead": bool(entry.get("is_lead", False)),
                }
            )
        return cleaned

    def _sync_members(self, team, entries):
        from django.db.models import Q

        cleaned = self._validate_members(entries)
        keep_ids = {str(entry["member_id"]) for entry in cleaned}
        existing = {
            str(m.member_id): m
            for m in TeamMembership.objects.filter(team=team).select_related("member")
        }
        from django.utils import timezone

        for member_id_str, membership in existing.items():
            if member_id_str not in keep_ids:
                TeamMembership.objects.filter(pk=membership.pk).update(
                    deleted_at=timezone.now(), is_active=False
                )

        existing_active = {
            str(m.member_id): m
            for m in TeamMembership.objects.filter(team=team).select_related("member")
        }
        for entry in cleaned:
            membership = existing_active.get(str(entry["member_id"]))
            if membership:
                membership.role = entry["role"]
                membership.is_lead = entry["is_lead"]
                membership.is_active = True
                membership.save()
            else:
                TeamMembership.objects.create(
                    workspace=self.context["workspace"],
                    team=team,
                    member_id=entry["member_id"],
                    role=entry["role"],
                    is_lead=entry["is_lead"],
                )

    def create(self, validated_data):
        entries = validated_data.pop("member_entries", [])
        team = Team.objects.create(workspace=self.context["workspace"], **validated_data)
        self._sync_members(team, entries)
        return team

    def update(self, instance, validated_data):
        entries = validated_data.pop("member_entries", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if entries is not None:
            self._sync_members(instance, entries)
        return instance


class MemberRoleSerializer(serializers.Serializer):
    user_id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    legacy_role = serializers.IntegerField(read_only=True)
    role = serializers.DictField(read_only=True, allow_null=True)
    is_owner = serializers.BooleanField(read_only=True)
    teams = serializers.ListField(read_only=True)
