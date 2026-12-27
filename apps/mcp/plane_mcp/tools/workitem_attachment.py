# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Files attached to a work item.

`read` returns an image or text inline for the model; `download_url` returns a
presigned link for everything else. The return union must stay intact -- the
image channel is lost if this ever collapses to a string.
"""

from __future__ import annotations

import mimetypes
import os
from typing import Any, Literal
from urllib.parse import urlparse

from fastmcp import FastMCP
from fastmcp.utilities.types import Image
from mcp.types import TextContent

from plane_mcp.attachments import (
    IMAGE_READ_LIMIT,
    READABLE_IMAGE_TYPES,
    READABLE_TEXT_TYPES,
    TEXT_READ_LIMIT,
    UPLOAD_SIZE_LIMIT,
    FileTooLargeError,
    attachment_to_dict,
    fetch_storage,
    fetch_validated_get,
    upload_attachment,
)
from plane_mcp.client import HttpError, get_plane_client_context
from plane_mcp.toolkit import Action, build_annotations, build_description, missing, needs

NAME = "workitem_attachment"
TITLE = "Work item attachments"

ACTIONS = (
    Action("list", ("project_id", "workitem_id"), read=True),
    Action(
        "read",
        ("project_id", "workitem_id", "attachment_id"),
        note="returns images and text inline; use download_url for anything else",
        read=True,
    ),
    Action("download_url", ("project_id", "workitem_id", "attachment_id"), read=True),
    Action("upload_from_url", ("project_id", "workitem_id", "url"), ("name",), open_world=True),
    Action("delete", ("project_id", "workitem_id", "attachment_id"), destructive=True),
)

FOOTER = (
    f"read supports PNG/JPEG/GIF/WEBP up to {IMAGE_READ_LIMIT // 1024 // 1024} MB and "
    f"TXT/MD/CSV/HTML/XML/YAML/JSON up to {TEXT_READ_LIMIT // 1024 // 1024} MB. "
    "Get attachment_id from the list action. upload_from_url fetches the file server-side, so "
    "the URL must be reachable without authentication and must not resolve to a private address."
)


def _endpoint(workspace_slug: str, project_id: str, workitem_id: str) -> str:
    return f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}/attachments"


def _list(client, workspace_slug: str, project_id: str, workitem_id: str) -> list[dict[str, Any]]:
    attachments = client.get(_endpoint(workspace_slug, project_id, workitem_id))
    return attachments if isinstance(attachments, list) else []


def _find(client, workspace_slug: str, project_id: str, workitem_id: str, attachment_id: str) -> dict[str, Any]:
    """Locate attachment metadata. The retrieve endpoint returns bytes, so list instead."""
    try:
        attachments = _list(client, workspace_slug, project_id, workitem_id)
    except HttpError as exc:
        raise ValueError(f"Failed to fetch attachment metadata: HTTP {exc.status_code} - {exc.response}") from exc
    attachment = next((a for a in attachments if a.get("id") == attachment_id), None)
    if attachment is None:
        raise ValueError(f"Attachment {attachment_id!r} not found on work item {workitem_id!r}")
    return attachment


def _download_url(client, workspace_slug: str, project_id: str, workitem_id: str, attachment_id: str) -> str:
    try:
        return client.redirect_target(f"{_endpoint(workspace_slug, project_id, workitem_id)}/{attachment_id}")
    except HttpError as exc:
        raise ValueError(f"Failed to get download URL: HTTP {exc.status_code} - {exc.response}") from exc


def _read(client, workspace_slug: str, project_id: str, workitem_id: str, attachment_id: str):
    attachment = _find(client, workspace_slug, project_id, workitem_id, attachment_id)
    attrs = attachment.get("attributes") or {}
    name = attrs.get("name") or attachment_id
    content_type = attrs.get("type") or ""
    if not content_type or content_type == "application/octet-stream":
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"

    is_image = content_type in READABLE_IMAGE_TYPES
    is_text = content_type in READABLE_TEXT_TYPES
    if not is_image and not is_text:
        raise ValueError(
            f"Unsupported content type {content_type!r} for file {name!r}. Supported: "
            "PNG/JPEG/GIF/WEBP (images) and TXT/MD/CSV/HTML/XML/YAML/JSON (text). "
            "For PDFs and Office documents use the download_url action."
        )

    url = _download_url(client, workspace_slug, project_id, workitem_id, attachment_id)
    limit = IMAGE_READ_LIMIT if is_image else TEXT_READ_LIMIT
    try:
        payload = fetch_storage(url, limit)
    except FileTooLargeError:
        raise ValueError(
            f"{name!r} exceeds the {limit // 1024 // 1024} MB limit. Use the download_url action instead."
        ) from None
    except ValueError as exc:
        raise ValueError(f"Failed to fetch attachment content: {exc}") from None
    if is_image:
        # FastMCP Image(format=X) sets the MIME type to "image/X", so strip the prefix.
        return Image(data=payload, format=content_type.removeprefix("image/"))
    # A content block, not a bare string: a string a tool returns is a refusal
    # (see tools/__init__.py), and a file may well begin with "Error:".
    return TextContent(type="text", text=payload.decode("utf-8", errors="replace"))


def _upload(client, workspace_slug: str, project_id: str, workitem_id: str, url: str, name: str):
    try:
        response = fetch_validated_get(url, max_bytes=UPLOAD_SIZE_LIMIT)
        response.raise_for_status()
    except ValueError as exc:
        # Without the URL: it can be a presigned link, and this text is logged.
        raise ValueError(f"Failed to fetch the file from the URL: {exc}") from None

    declared = response.headers.get("Content-Length")
    payload = response.content
    size = max(int(declared) if declared else 0, len(payload))
    if size > UPLOAD_SIZE_LIMIT:
        raise ValueError(
            f"The file at the URL is too large ({size // 1024 // 1024} MB). Maximum allowed "
            f"size is {UPLOAD_SIZE_LIMIT // 1024 // 1024} MB."
        )

    filename = name or os.path.basename(urlparse(url).path.rstrip("/")) or "attachment"
    raw_type = response.headers.get("Content-Type", "")
    content_type = raw_type.split(";")[0].strip() if raw_type else ""
    if not content_type or content_type == "application/octet-stream":
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    try:
        attachment = upload_attachment(
            client, _endpoint(workspace_slug, project_id, workitem_id), payload, filename, content_type
        )
    except HttpError as exc:
        raise ValueError(f"Failed to upload attachment: HTTP {exc.status_code} - {exc.response}") from exc
    except ValueError as exc:
        raise ValueError(f"Failed to upload attachment: {exc}") from None
    # The API answers the record as it was before the upload was confirmed.
    return attachment_to_dict({**attachment, "is_uploaded": True}, workspace_slug)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Files attached to a work item.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workitem_attachment(
        action: Literal["list", "read", "download_url", "upload_from_url", "delete"],
        project_id: str = "",
        workitem_id: str = "",
        attachment_id: str = "",
        url: str = "",
        name: str = "",
    ) -> Image | TextContent | list[dict[str, Any]] | dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if error := needs(action, project_id=project_id, workitem_id=workitem_id):
            return error

        if action == "list":
            attachments = _list(client, workspace_slug, project_id, workitem_id)
            return [attachment_to_dict(a, workspace_slug) for a in attachments]

        if action == "upload_from_url":
            if not url:
                return missing(action, "url")
            return _upload(client, workspace_slug, project_id, workitem_id, url, name)

        if not attachment_id:
            return missing(action, "attachment_id")

        if action == "read":
            return _read(client, workspace_slug, project_id, workitem_id, attachment_id)

        if action == "download_url":
            attachment = _find(client, workspace_slug, project_id, workitem_id, attachment_id)
            attrs = attachment.get("attributes") or {}
            return {
                "download_url": _download_url(client, workspace_slug, project_id, workitem_id, attachment_id),
                "attachment_id": attachment_id,
                "name": attrs.get("name") or attachment_id,
            }

        client.delete(f"{_endpoint(workspace_slug, project_id, workitem_id)}/{attachment_id}")
        return None
