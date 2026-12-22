# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.core.exceptions import ValidationError
from django.db import models

# Module imports
from .base import BaseModel

ROLE_CHOICES = ((20, "Admin"), (18, "Manager"), (15, "Member"), (5, "Guest"))


def _validate_capability(value: str) -> None:
    # Imported here: the utils module imports the models package, so a top-level import would cycle.
    from plane.utils.access_policy import CAPABILITIES

    if value not in CAPABILITIES:
        raise ValidationError(f"Unknown capability: {value}")


class InstanceAccessPolicy(BaseModel):
    """The instance-wide ceiling for one capability and one role, set in god-mode.

    A missing row means the baseline applies. The Admin row is fixed to allowed by the API.
    """

    capability = models.CharField(max_length=64, validators=[_validate_capability])
    role = models.IntegerField(choices=ROLE_CHOICES)
    allowed = models.BooleanField(default=True)

    class Meta:
        db_table = "instance_access_policies"
        verbose_name = "Instance Access Policy"
        verbose_name_plural = "Instance Access Policies"
        constraints = [
            models.UniqueConstraint(fields=["capability", "role"], name="instance_access_policy_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.capability}:{self.role}={self.allowed}"


class WorkspaceAccessPolicy(BaseModel):
    """A workspace's restriction for one capability and one role. It can only narrow the ceiling."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="access_policies")
    capability = models.CharField(max_length=64, validators=[_validate_capability])
    role = models.IntegerField(choices=ROLE_CHOICES)
    allowed = models.BooleanField(default=True)

    class Meta:
        db_table = "workspace_access_policies"
        verbose_name = "Workspace Access Policy"
        verbose_name_plural = "Workspace Access Policies"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "capability", "role"], name="workspace_access_policy_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.workspace_id}:{self.capability}:{self.role}={self.allowed}"
