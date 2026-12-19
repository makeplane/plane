# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .project import ProjectBaseModel


class MindMap(ProjectBaseModel):
    name = models.CharField(max_length=255)

    class Meta:
        verbose_name = "Mind Map"
        verbose_name_plural = "Mind Maps"
        db_table = "mindmaps"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} <{self.project.name}>"


class MindMapNode(ProjectBaseModel):
    mindmap = models.ForeignKey(MindMap, on_delete=models.CASCADE, related_name="nodes")
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        related_name="children",
        null=True,
        blank=True,
    )
    text = models.TextField(blank=True)
    position = models.IntegerField(default=0)
    # DO_NOTHING and no DB constraint: a deleted module keeps the node and the id. Modules are soft deleted, and the
    # deletion task would clear a SET_NULL binding, so the node could no longer report `module_unavailable`. The
    # serializer treats a missing, deleted or archived module as unavailable.
    module = models.ForeignKey(
        "db.Module",
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        related_name="mindmap_nodes",
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "Mind Map Node"
        verbose_name_plural = "Mind Map Nodes"
        db_table = "mindmap_nodes"
        ordering = ("position", "created_at")

    def __str__(self):
        return self.text or str(self.id)


class MindMapLink(ProjectBaseModel):
    mindmap = models.ForeignKey(MindMap, on_delete=models.CASCADE, related_name="links")
    source = models.ForeignKey(MindMapNode, on_delete=models.CASCADE, related_name="links_out")
    target = models.ForeignKey(MindMapNode, on_delete=models.CASCADE, related_name="links_in")
    label = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "Mind Map Link"
        verbose_name_plural = "Mind Map Links"
        db_table = "mindmap_links"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["source", "target"],
                condition=Q(deleted_at__isnull=True),
                name="mindmap_link_unique_pair_when_deleted_at_null",
            ),
            models.CheckConstraint(
                condition=~Q(source=models.F("target")),
                name="mindmap_link_source_not_target",
            ),
        ]

    def __str__(self):
        return f"{self.source_id} -> {self.target_id}"
