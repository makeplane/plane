# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""created_by, updated_by and deleted_at are read-only on every model serializer: the server sets them."""

import pkgutil
from importlib import import_module

import pytest
from rest_framework.serializers import ModelSerializer

from plane.utils.serializers import AUDIT_FIELDS

SERIALIZER_PACKAGES = (
    "plane.app.serializers",
    "plane.api.serializers",
    "plane.space.serializer",
    "plane.license.api.serializers",
)


def _subclasses(cls):
    for subclass in cls.__subclasses__():
        yield subclass
        yield from _subclasses(subclass)


def _model_serializers():
    """Every model serializer defined in the serializer packages."""
    for package in SERIALIZER_PACKAGES:
        for module in pkgutil.walk_packages(import_module(package).__path__, f"{package}."):
            import_module(module.name)
    return {
        cls
        for cls in _subclasses(ModelSerializer)
        if cls.__module__.startswith(SERIALIZER_PACKAGES) and hasattr(getattr(cls, "Meta", None), "model")
    }


@pytest.mark.unit
def test_audit_fields_are_read_only_on_every_serializer():
    serializers = _model_serializers()
    # Each package is really walked
    for package in SERIALIZER_PACKAGES:
        assert any(cls.__module__.startswith(package) for cls in serializers), package

    writable = sorted(
        f"{cls.__module__}.{cls.__name__}.{name}"
        for cls in serializers
        for name, field in cls().fields.items()
        if name in AUDIT_FIELDS and not field.read_only
    )
    assert writable == []
