# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models

# Third party imports
from rest_framework import serializers

# Module imports
from plane.utils.serializers import ReadOnlyAuditFieldsMixin


# Distinguishes "the instance has no such attribute" from "the attribute is None".
_MISSING = object()


class BaseSerializer(ReadOnlyAuditFieldsMixin, serializers.ModelSerializer):
    """
    Base serializer providing common functionality for all model serializers.

    Features field filtering, dynamic expansion of related fields, and standardized
    primary key handling for consistent API responses across the application.
    """

    id = serializers.PrimaryKeyRelatedField(read_only=True)

    # Per-serializer overrides for the shared `expand` mapper used in
    # `to_representation`. That mapper is keyed by field name, so a name like
    # `parent` can only point at one serializer (Issue's). A serializer whose
    # same-named relation targets a different model declares it here so the
    # field is expanded with the right serializer instead of being mis-expanded.
    expansion_overrides = {}

    def __init__(self, *args, **kwargs):
        """Store the optional `fields`/`expand` arguments before initialising DRF."""
        # If 'fields' is provided in the arguments, remove it and store it separately.
        # This is done so as not to pass this custom argument up to the superclass.
        fields = kwargs.pop("fields", [])
        self.expand = kwargs.pop("expand", []) or []

        # Call the initialization of the superclass.
        super().__init__(*args, **kwargs)

        # If 'fields' was provided, filter the fields of the serializer accordingly.
        if fields:
            self.fields = self._filter_fields(fields=fields)

    def _filter_fields(self, fields):
        """
        Adjust the serializer's fields based on the provided 'fields' list.

        :param fields: List or dictionary specifying which
        fields to include in the serializer.
        :return: The updated fields for the serializer.
        """
        # Check each field_name in the provided fields.
        for field_name in fields:
            # If the field is a dictionary (indicating nested fields),
            # loop through its keys and values.
            if isinstance(field_name, dict):
                for key, value in field_name.items():
                    # If the value of this nested field is a list,
                    # perform a recursive filter on it.
                    if isinstance(value, list):
                        self._filter_fields(self.fields[key], value)

        # Create a list to store allowed fields.
        allowed = []
        for item in fields:
            # If the item is a string, it directly represents a field's name.
            if isinstance(item, str):
                allowed.append(item)
            # If the item is a dictionary, it represents a nested field.
            # Add the key of this dictionary to the allowed list.
            elif isinstance(item, dict):
                allowed.append(list(item.keys())[0])

        # Convert the current serializer's fields and the allowed fields to sets.
        existing = set(self.fields)
        allowed = set(allowed)

        # Remove fields from the serializer that aren't in the 'allowed' list.
        for field_name in existing - allowed:
            self.fields.pop(field_name)

        return self.fields

    def to_representation(self, instance):
        """Serialize the instance, expanding any requested related fields."""
        response = super().to_representation(instance)

        # Ensure 'expand' is iterable before processing
        if self.expand:
            for expand in self.expand:
                if expand in self.fields:
                    # Import all the expandable serializers
                    from . import (
                        IssueSerializer,
                        IssueLiteSerializer,
                        ProjectLiteSerializer,
                        StateLiteSerializer,
                        UserLiteSerializer,
                        WorkspaceLiteSerializer,
                        EstimatePointSerializer,
                    )

                    # Expansion mapper
                    expansion = {
                        "user": UserLiteSerializer,
                        "workspace": WorkspaceLiteSerializer,
                        "project": ProjectLiteSerializer,
                        "default_assignee": UserLiteSerializer,
                        "project_lead": UserLiteSerializer,
                        "state": StateLiteSerializer,
                        "created_by": UserLiteSerializer,
                        "updated_by": UserLiteSerializer,
                        "issue": IssueSerializer,
                        "actor": UserLiteSerializer,
                        "owned_by": UserLiteSerializer,
                        "members": UserLiteSerializer,
                        "parent": IssueLiteSerializer,
                        "estimate_point": EstimatePointSerializer,
                    }
                    # Let a serializer redirect a field to a model-appropriate
                    # serializer (e.g. a page's `parent` is a page, not an issue)
                    expansion.update(self.expansion_overrides or {})
                    # Check if field in expansion  then expand the field
                    if expand in expansion:
                        # Resolve against the instance rather than guessing arity from the
                        # already-serialized value: a to-many relation the serializer does
                        # not render is not a list in `response`. `_MISSING` separates "no
                        # such relation" from "the relation is null" -- a missing reverse
                        # relation raises RelatedObjectDoesNotExist, an AttributeError.
                        related = getattr(instance, expand, _MISSING)
                        if isinstance(related, models.Manager):
                            response[expand] = expansion[expand](related, many=True, context=self.context).data
                        elif isinstance(related, models.Model):
                            response[expand] = expansion[expand](related, context=self.context).data
                        elif related is None:
                            # A null relation stays null, matching the unexpanded
                            # response. Serializing None emits an object built from the
                            # nested serializer's defaults instead, which is what made
                            # `expand` unusable for `updated_by`: it is null until the
                            # first update.
                            response[expand] = None
                        # Anything else means `expand` names something that is not a
                        # relation on this instance -- a queryset annotation or a
                        # SerializerMethodField of the same name. Leave the value the
                        # serializer already produced rather than clobbering it.
                    else:
                        # You might need to handle this case differently
                        response[expand] = getattr(instance, f"{expand}_id", None)

        return response
