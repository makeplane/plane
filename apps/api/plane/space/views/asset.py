# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid

# Django imports
from django.conf import settings
from django.db.models import Q
from django.http import HttpResponseRedirect
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from plane.bgtasks.storage_metadata_task import get_asset_object_metadata
from plane.db.models import DeployBoard, FileAsset, Issue, IssueComment
from plane.settings.storage import S3Storage
from plane.throttles.asset import AssetUserRateThrottle
from plane.utils.path_validator import sanitize_filename

# Module imports
from .base import BaseAPIView


def _is_own_board_comment(comment_id, deploy_board, user):
    """An EXTERNAL comment in the board's project + workspace authored by the user."""
    return IssueComment.objects.filter(
        id=comment_id,
        project_id=deploy_board.project_id,
        workspace_id=deploy_board.workspace_id,
        access="EXTERNAL",
        actor=user,
    ).exists()


def _own_comment_assets(manager, deploy_board, user):
    """The user's own comment-image assets: unbound, or on their own EXTERNAL comment of the board.

    Keeps a removed project member from changing the attachments and description images they uploaded earlier.
    """
    return manager.filter(
        Q(comment_id__isnull=True)
        | Q(
            comment__project_id=deploy_board.project_id,
            comment__access="EXTERNAL",
            comment__actor=user,
        ),
        workspace=deploy_board.workspace,
        project_id=deploy_board.project_id,
        created_by=user,
        entity_type=FileAsset.EntityTypeContext.COMMENT_DESCRIPTION,
    )


class EntityAssetEndpoint(BaseAPIView):
    # The anonymous limit covers GET, which is open to visitors
    throttle_classes = [AnonRateThrottle, AssetUserRateThrottle]

    def get_permissions(self):
        if self.request.method == "GET":
            permission_classes = [AllowAny]
        else:
            permission_classes = [IsAuthenticated]
        return [permission() for permission in permission_classes]

    def get(self, request, anchor, pk):
        deploy_board = DeployBoard.objects.filter(anchor=anchor, entity_name="project").first()
        if not deploy_board:
            return Response(
                {"error": "Requested resource could not be found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Only assets of content the public board shows: issues from issue_objects (no
        # draft/archived/triage) and EXTERNAL comments on those issues, as the space issue views.
        visible_issues = Issue.issue_objects.filter(
            project_id=deploy_board.project_id, workspace_id=deploy_board.workspace_id
        ).values("id")
        visible = Q(
            entity_type=FileAsset.EntityTypeContext.ISSUE_DESCRIPTION,
            issue_id__in=visible_issues,
        ) | Q(
            entity_type=FileAsset.EntityTypeContext.COMMENT_DESCRIPTION,
            comment__access="EXTERNAL",
            comment__issue_id__in=visible_issues,
        )
        # An image in a comment not yet posted is unbound; only its uploader may load it meanwhile
        if request.user.is_authenticated:
            visible |= Q(
                entity_type=FileAsset.EntityTypeContext.COMMENT_DESCRIPTION,
                comment__isnull=True,
                created_by=request.user,
            )
        asset = FileAsset.objects.filter(
            visible,
            workspace_id=deploy_board.workspace_id,
            project_id=deploy_board.project_id,
            pk=pk,
        ).first()
        if asset is None:
            return Response(
                {"error": "The requested asset could not be found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check if the asset is uploaded
        if not asset.is_uploaded:
            return Response(
                {"error": "The requested asset could not be found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Get the presigned URL. Inline only for an allow-listed image type, which S3Storage
        # pins as the response Content-Type; any other type downloads.
        storage = S3Storage(request=request)
        # Generate a presigned URL to share an S3 object
        signed_url = storage.generate_presigned_url(
            object_name=asset.asset.name,
            filename=asset.attributes.get("name"),
            disposition="inline",
            content_type=asset.attributes.get("type"),
        )
        # Redirect to the signed URL
        return HttpResponseRedirect(signed_url)

    def post(self, request, anchor):
        # Get the deploy board
        deploy_board = DeployBoard.objects.filter(anchor=anchor, entity_name="project").first()
        # Check if the project is published
        if not deploy_board:
            return Response({"error": "Project is not published"}, status=status.HTTP_404_NOT_FOUND)

        # Public uploads are only for comment images on boards with comments enabled
        if not deploy_board.is_comments_enabled:
            return Response(
                {"error": "Comments are not enabled for this project"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the asset
        name = sanitize_filename(request.data.get("name")) or "unnamed"
        type = request.data.get("type", "image/jpeg")
        if "size" in request.data and request.data.get("size") is None:
            return Response(
                {"error": "Invalid size.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            raw_size = request.data.get("size", settings.FILE_SIZE_LIMIT)
            size = int(raw_size) if raw_size is not None else settings.FILE_SIZE_LIMIT
        except (TypeError, ValueError, OverflowError):
            return Response(
                {"error": "Invalid size.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        entity_type = request.data.get("entity_type", "")
        # The client sends "" for a comment that does not exist yet; keep such uploads unbound
        entity_identifier = request.data.get("entity_identifier") or None

        # Clamp the client-provided size to [1, FILE_SIZE_LIMIT] so the signed
        # upload policy cannot exceed the instance limit and always carries a
        # valid content-length-range bound
        if size <= 0:
            return Response(
                {"error": "Invalid size.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        size_limit = min(size, settings.FILE_SIZE_LIMIT)

        # Check if the entity type is allowed
        if entity_type != FileAsset.EntityTypeContext.COMMENT_DESCRIPTION:
            return Response(
                {"error": "Invalid entity type.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # An existing comment must be the caller's own comment on this board
        if entity_identifier and not _is_own_board_comment(entity_identifier, deploy_board, request.user):
            return Response({"error": "Comment not found"}, status=status.HTTP_404_NOT_FOUND)

        # Check if the file type is allowed
        allowed_types = [
            "image/jpeg",
            "image/png",
            "image/webp",
            "image/jpg",
            "image/gif",
        ]
        if type not in allowed_types:
            return Response(
                {
                    "error": "Invalid file type. Only JPEG, PNG, WebP, JPG and GIF files are allowed.",
                    "status": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # asset key
        asset_key = f"{deploy_board.workspace_id}/{uuid.uuid4().hex}-{name}"

        # Create a File Asset
        asset = FileAsset.objects.create(
            attributes={"name": name, "type": type, "size": size_limit},
            asset=asset_key,
            size=size_limit,
            workspace=deploy_board.workspace,
            created_by=request.user,
            entity_type=entity_type,
            project_id=deploy_board.project_id,
            comment_id=entity_identifier,
        )

        # Get the presigned URL
        storage = S3Storage(request=request)
        # Generate a presigned URL to share an S3 object
        presigned_url = storage.generate_presigned_post(object_name=asset_key, file_type=type, file_size=size_limit)
        # Return the presigned URL
        return Response(
            {
                "upload_data": presigned_url,
                "asset_id": str(asset.id),
                "asset_url": asset.asset_url,
            },
            status=status.HTTP_200_OK,
        )

    def patch(self, request, anchor, pk):
        # Get the deploy board
        deploy_board = DeployBoard.objects.filter(anchor=anchor, entity_name="project").first()
        # Check if the project is published
        if not deploy_board:
            return Response({"error": "Project is not published"}, status=status.HTTP_404_NOT_FOUND)

        # A public-site user may only update assets they created.
        asset = _own_comment_assets(FileAsset.objects, deploy_board, request.user).filter(id=pk).first()
        if asset is None:
            return Response({"error": "The requested asset could not be found."}, status=status.HTTP_404_NOT_FOUND)
        # get the storage metadata
        asset.is_uploaded = True
        # get the storage metadata
        if not asset.storage_metadata:
            get_asset_object_metadata.delay(str(asset.id))

        # update the attributes
        asset.attributes = request.data.get("attributes", asset.attributes)
        # save the asset
        asset.save(update_fields=["attributes", "is_uploaded"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request, anchor, pk):
        # Get the deploy board
        deploy_board = DeployBoard.objects.filter(anchor=anchor, entity_name="project").first()
        # Check if the project is published
        if not deploy_board:
            return Response({"error": "Project is not published"}, status=status.HTTP_404_NOT_FOUND)
        # A public-site user may only delete assets they created.
        asset = _own_comment_assets(FileAsset.objects, deploy_board, request.user).filter(id=pk).first()
        if asset is None:
            return Response({"error": "The requested asset could not be found."}, status=status.HTTP_404_NOT_FOUND)
        # Check deleted assets
        asset.is_deleted = True
        asset.deleted_at = timezone.now()
        # Save the asset
        asset.save(update_fields=["is_deleted", "deleted_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class AssetRestoreEndpoint(BaseAPIView):
    """Endpoint to restore a deleted assets."""

    def post(self, request, anchor, pk):
        # Get the deploy board
        deploy_board = DeployBoard.objects.filter(anchor=anchor, entity_name="project").first()
        # Check if the project is published
        if not deploy_board:
            return Response({"error": "Project is not published"}, status=status.HTTP_404_NOT_FOUND)

        # A public-site user may only restore assets they created.
        asset = _own_comment_assets(FileAsset.all_objects, deploy_board, request.user).filter(id=pk).first()
        if asset is None:
            return Response({"error": "The requested asset could not be found."}, status=status.HTTP_404_NOT_FOUND)
        asset.is_deleted = False
        asset.deleted_at = None
        asset.save(update_fields=["is_deleted", "deleted_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class EntityBulkAssetEndpoint(BaseAPIView):
    """Endpoint to bulk update assets."""

    def post(self, request, anchor, entity_id):
        # Get the deploy board
        deploy_board = DeployBoard.objects.filter(anchor=anchor, entity_name="project").first()
        # Check if the project is published
        if not deploy_board:
            return Response({"error": "Project is not published"}, status=status.HTTP_404_NOT_FOUND)

        if not deploy_board.is_comments_enabled:
            return Response(
                {"error": "Comments are not enabled for this project"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Assets may only be bound to the caller's own comment on this board
        if not _is_own_board_comment(entity_id, deploy_board, request.user):
            return Response({"error": "Comment not found"}, status=status.HTTP_404_NOT_FOUND)

        asset_ids = request.data.get("asset_ids", [])

        # Check if the asset ids are provided
        if not asset_ids:
            return Response({"error": "No asset ids provided."}, status=status.HTTP_400_BAD_REQUEST)

        # A public-site user may only rebind assets they created.
        assets = _own_comment_assets(FileAsset.objects, deploy_board, request.user).filter(id__in=asset_ids)
        if not assets.update(comment_id=entity_id):
            return Response(
                {"error": "The requested asset could not be found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
