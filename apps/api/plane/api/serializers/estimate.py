# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import Estimate, EstimatePoint
from plane.db.models.estimate import EstimateType
from plane.utils.estimate_types import validate_estimate_type, validate_time_unit
from plane.utils.project_currency import record_attribute_currency
from .base import BaseSerializer


class EstimateSerializer(BaseSerializer):
    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["workspace", "project", "deleted_at"]

    def validate(self, attrs):
        if "type" in attrs or "currency" in attrs:
            estimate_type = attrs.get("type", getattr(self.instance, "type", EstimateType.CATEGORIES))
            currency = attrs.get("currency", getattr(self.instance, "currency", ""))
            project = self.context.get("project") or getattr(self.instance, "project", None)
            attrs["currency"] = validate_estimate_type(estimate_type, currency, getattr(project, "id", None))
        if "type" in attrs or "time_unit" in attrs:
            estimate_type = attrs.get("type", getattr(self.instance, "type", EstimateType.CATEGORIES))
            attrs["time_unit"] = validate_time_unit(
                estimate_type, attrs.get("time_unit", getattr(self.instance, "time_unit", ""))
            )
        return attrs

    def create(self, validated_data):
        validated_data["workspace"] = self.context["workspace"]
        validated_data["project"] = self.context["project"]
        estimate = super().create(validated_data)
        record_attribute_currency(estimate)
        return estimate

    def update(self, instance, validated_data):
        estimate = super().update(instance, validated_data)
        record_attribute_currency(estimate)
        return estimate


class EstimatePointSerializer(BaseSerializer):
    def validate(self, data):
        if not data:
            raise serializers.ValidationError("Estimate points are required")
        value = data.get("value")
        if value and len(value) > 20:
            raise serializers.ValidationError("Value can't be more than 20 characters")
        return data

    class Meta:
        model = EstimatePoint
        fields = "__all__"
        read_only_fields = ["estimate", "workspace", "project"]
