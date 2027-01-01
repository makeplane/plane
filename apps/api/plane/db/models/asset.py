# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from uuid import uuid4

# Django import
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

# Module import
from plane.utils.path_validator import sanitize_filename

from .base import BaseModel
from .page import Page, ProjectPage
from .project import ROLE, ProjectMember


def get_upload_path(instance, filename):
    filename = sanitize_filename(filename) or uuid4().hex
    if instance.workspace_id is not None:
        return f"{instance.workspace.id}/{uuid4().hex}-{filename}"
    return f"user-{uuid4().hex}-{filename}"


def file_size(value):
    if value.size > settings.FILE_SIZE_LIMIT:
        raise ValidationError("File too large. Size should not exceed 5 MB.")


class FileAsset(BaseModel):
    """
    A file asset.
    """

    class EntityTypeContext(models.TextChoices):
        ISSUE_ATTACHMENT = "ISSUE_ATTACHMENT"
        ISSUE_DESCRIPTION = "ISSUE_DESCRIPTION"
        COMMENT_DESCRIPTION = "COMMENT_DESCRIPTION"
        PAGE_DESCRIPTION = "PAGE_DESCRIPTION"
        USER_COVER = "USER_COVER"
        USER_AVATAR = "USER_AVATAR"
        WORKSPACE_LOGO = "WORKSPACE_LOGO"
        PROJECT_COVER = "PROJECT_COVER"
        DRAFT_ISSUE_ATTACHMENT = "DRAFT_ISSUE_ATTACHMENT"
        DRAFT_ISSUE_DESCRIPTION = "DRAFT_ISSUE_DESCRIPTION"

    attributes = models.JSONField(default=dict)
    asset = models.FileField(upload_to=get_upload_path, max_length=800)
    user = models.ForeignKey("db.User", on_delete=models.CASCADE, null=True, related_name="assets")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, null=True, related_name="assets")
    draft_issue = models.ForeignKey("db.DraftIssue", on_delete=models.CASCADE, null=True, related_name="assets")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, null=True, related_name="assets")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, null=True, related_name="assets")
    comment = models.ForeignKey("db.IssueComment", on_delete=models.CASCADE, null=True, related_name="assets")
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, null=True, related_name="assets")
    entity_type = models.CharField(max_length=255, null=True, blank=True)
    entity_identifier = models.CharField(max_length=255, null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    external_source = models.CharField(max_length=255, null=True, blank=True)
    size = models.FloatField(default=0)
    is_uploaded = models.BooleanField(default=False)
    storage_metadata = models.JSONField(default=dict, null=True, blank=True)

    class Meta:
        verbose_name = "File Asset"
        verbose_name_plural = "File Assets"
        db_table = "file_assets"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["entity_type"], name="asset_entity_type_idx"),
            models.Index(fields=["entity_identifier"], name="asset_entity_identifier_idx"),
            models.Index(fields=["entity_type", "entity_identifier"], name="asset_entity_idx"),
            models.Index(fields=["asset"], name="asset_asset_idx"),
        ]

    def __str__(self):
        return str(self.asset)

    @property
    def asset_url(self):
        if (
            self.entity_type == self.EntityTypeContext.WORKSPACE_LOGO
            or self.entity_type == self.EntityTypeContext.USER_AVATAR
            or self.entity_type == self.EntityTypeContext.USER_COVER
            or self.entity_type == self.EntityTypeContext.PROJECT_COVER
        ):
            return f"/api/assets/v2/static/{self.id}/"

        if self.entity_type == self.EntityTypeContext.ISSUE_ATTACHMENT:
            return f"/api/assets/v2/workspaces/{self.workspace.slug}/projects/{self.project_id}/issues/{self.issue_id}/attachments/{self.id}/"  # noqa: E501

        if self.entity_type in [
            self.EntityTypeContext.ISSUE_DESCRIPTION,
            self.EntityTypeContext.COMMENT_DESCRIPTION,
            self.EntityTypeContext.PAGE_DESCRIPTION,
            self.EntityTypeContext.DRAFT_ISSUE_DESCRIPTION,
        ]:
            # Description assets are not always project-bound. Workspace-level
            # pages have no project (Page relates to projects through a M2M),
            # and WorkspaceFileAssetEndpoint never sets project_id, so the
            # column is NULL for those assets. Interpolating it would emit
            # `projects/None/`, which 404s. Fall back to the workspace-scoped
            # route instead, mirroring the two branches the clients' own URL
            # builder (`getEditorAssetSrc`) already picks between.
            if self.project_id is None:
                return f"/api/assets/v2/workspaces/{self.workspace.slug}/{self.id}/"
            return f"/api/assets/v2/workspaces/{self.workspace.slug}/projects/{self.project_id}/{self.id}/"

        return None

    def is_project_accessible_to(self, user):
        """Return whether ``user`` may read this asset within its project.

        The user must be an active member of the project that owns the asset. That is
        ``project_id`` or, for rows that never got one (workspace uploads, bulk-bound
        comment/page assets, legacy editor uploads), the project of the bound issue,
        comment or project page. A restricted guest (a GUEST of a project with
        ``guest_view_all_features`` off) only reaches the assets of issues they created,
        together with those issues' comments, of pages they own, and the project cover: the
        rules ``issue_hidden_from_guest`` and ``ProjectPagePermission`` apply to the issue
        sub-resource and page endpoints.
        Draft assets are only reachable by the user who created them, and the files of a
        private page by its owner, as on the page endpoints.

        Callers still check workspace access (the endpoint's permission class or
        ``allow_permission(..., level="WORKSPACE")``). Lives on the model so the app and
        external-API asset views share one rule.

        Assets bound to nothing project-owned (workspace logos, user avatars and covers,
        workspace-level pages) are workspace-level, so this returns True for them.
        """
        if self.draft_issue_id or self.entity_type in (
            self.EntityTypeContext.DRAFT_ISSUE_ATTACHMENT,
            self.EntityTypeContext.DRAFT_ISSUE_DESCRIPTION,
        ):
            return self.created_by_id == user.id

        # One query: the owning entity's project and, for a guest, the issue's creator.
        # Joins rather than Issue.objects, so archived and draft issues still resolve.
        owner = (
            FileAsset.all_objects.filter(pk=self.pk)
            .annotate(
                page_project_id=models.Subquery(
                    ProjectPage.objects.filter(page_id=models.OuterRef("page_id")).values("project_id")[:1]
                )
            )
            .values(
                "issue__project_id",
                "issue__created_by_id",
                "comment__project_id",
                "comment__issue_id",
                "comment__issue__created_by_id",
                "page_project_id",
                "page__access",
                "page__owned_by_id",
            )
            .first()
        ) or {}
        # The join also resolves an archived or deleted page.
        if owner.get("page__access") == Page.PRIVATE_ACCESS and owner.get("page__owned_by_id") != user.id:
            return False
        project_id = (
            self.project_id
            or owner.get("issue__project_id")
            or owner.get("comment__project_id")
            or owner.get("page_project_id")
        )
        if project_id is None:
            return True
        # Scope the membership to the asset's workspace as well as its project.
        membership = (
            ProjectMember.objects.filter(
                member=user,
                workspace_id=self.workspace_id,
                project_id=project_id,
                is_active=True,
            )
            .values("role", "project__guest_view_all_features")
            .first()
        )
        if membership is None:
            return False
        if membership["role"] != ROLE.GUEST.value or membership["project__guest_view_all_features"]:
            return True

        if self.issue_id:
            return owner.get("issue__created_by_id") == user.id
        if self.comment_id:
            return owner.get("comment__issue__created_by_id") == user.id
        if self.page_id:
            return owner.get("page__owned_by_id") == user.id
        # Nothing bound: only the project cover is project-level, the rest is not for restricted guests.
        return self.entity_type == self.EntityTypeContext.PROJECT_COVER
