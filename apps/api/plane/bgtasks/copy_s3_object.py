# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid
import base64
import requests
from bs4 import BeautifulSoup

# Django imports
from django.conf import settings
from django.db import transaction
from django.db.models import Q

# Module imports
from plane.db.models import FileAsset, Page, Issue, ProjectPage, User
from plane.utils.exception_logger import log_exception
from plane.settings.storage import S3Storage
from celery import shared_task
from plane.utils.url import normalize_url_path
from plane.utils.uuid import is_valid_uuid


def get_entity_id_field(entity_type, entity_id):
    entity_mapping = {
        FileAsset.EntityTypeContext.WORKSPACE_LOGO: {"workspace_id": entity_id},
        FileAsset.EntityTypeContext.PROJECT_COVER: {"project_id": entity_id},
        FileAsset.EntityTypeContext.USER_AVATAR: {"user_id": entity_id},
        FileAsset.EntityTypeContext.USER_COVER: {"user_id": entity_id},
        FileAsset.EntityTypeContext.ISSUE_ATTACHMENT: {"issue_id": entity_id},
        FileAsset.EntityTypeContext.ISSUE_DESCRIPTION: {"issue_id": entity_id},
        FileAsset.EntityTypeContext.PAGE_DESCRIPTION: {"page_id": entity_id},
        FileAsset.EntityTypeContext.COMMENT_DESCRIPTION: {"comment_id": entity_id},
        FileAsset.EntityTypeContext.DRAFT_ISSUE_DESCRIPTION: {"draft_issue_id": entity_id},
    }
    return entity_mapping.get(entity_type, {})


def extract_asset_ids(html, tag):
    try:
        soup = BeautifulSoup(html, "html.parser")
        # Only uploaded assets carry a UUID src; external image URLs must not reach id__in
        return [tag.get("src") for tag in soup.find_all(tag) if tag.get("src") and is_valid_uuid(tag.get("src"))]
    except Exception as e:
        log_exception(e)
        return []


def replace_asset_ids(html, tag, duplicated_assets):
    if not html or not duplicated_assets:
        return html
    try:
        soup = BeautifulSoup(html, "html.parser")
        for mention_tag in soup.find_all(tag):
            for asset in duplicated_assets:
                if mention_tag.get("src") == asset["old_asset_id"]:
                    mention_tag["src"] = asset["new_asset_id"]
        return str(soup)
    except Exception as e:
        log_exception(e)
        return html


def replace_asset_ids_in_json(description_json, duplicated_assets):
    """Replace copied asset IDs in imageComponent nodes of a ProseMirror/Tiptap JSON document."""
    if not description_json or not duplicated_assets:
        return description_json, False

    asset_map = {asset["old_asset_id"]: asset["new_asset_id"] for asset in duplicated_assets}

    def _walk(node):
        if isinstance(node, list):
            changed = False
            new_list = []
            for item in node:
                new_item, item_changed = _walk(item)
                changed = changed or item_changed
                new_list.append(new_item)
            return (new_list, True) if changed else (node, False)

        if isinstance(node, dict):
            changed = False
            new_dict = None
            if node.get("type") in ("imageComponent", "image-component") and isinstance(node.get("attrs"), dict):
                src = node["attrs"].get("src")
                if src in asset_map:
                    new_dict = dict(node)
                    new_attrs = dict(node["attrs"])
                    new_attrs["src"] = asset_map[src]
                    new_dict["attrs"] = new_attrs
                    changed = True

            for key, value in node.items():
                if key == "attrs" and changed:
                    continue
                if isinstance(value, (dict, list)):
                    new_val, val_changed = _walk(value)
                    if val_changed:
                        if new_dict is None:
                            new_dict = dict(node)
                        new_dict[key] = new_val
                        changed = True

            return (new_dict, True) if changed else (node, False)

        return node, False

    return _walk(description_json)


def replace_asset_ids_in_binary(description_binary, duplicated_assets):
    """Swap equal-length UUID asset IDs in an existing Yjs binary update without replacing the doc."""
    if not description_binary or not duplicated_assets:
        return description_binary, False

    raw = bytes(description_binary)
    updated = raw
    for asset in duplicated_assets:
        old_bytes = asset["old_asset_id"].encode("ascii")
        new_bytes = asset["new_asset_id"].encode("ascii")
        # Only perform same-length swaps so lib0 varUint string prefixes remain valid
        if len(old_bytes) == len(new_bytes) and old_bytes in updated:
            updated = updated.replace(old_bytes, new_bytes)

    return (updated, True) if updated != raw else (description_binary, False)


def _apply_asset_id_replacements(entity, duplicated_assets, tag):
    """Apply asset ID swaps to a freshly loaded entity in memory and return modified field names."""
    if not duplicated_assets:
        return []

    update_fields = []
    current_html = entity.description_html or ""
    updated_html = replace_asset_ids(current_html, tag, duplicated_assets)
    if updated_html != current_html:
        entity.description_html = updated_html
        update_fields.extend(["description_html", "description_stripped"])

    if entity.description_json:
        updated_json, json_changed = replace_asset_ids_in_json(entity.description_json, duplicated_assets)
        if json_changed:
            entity.description_json = updated_json
            update_fields.append("description_json")

    if entity.description_binary:
        updated_binary, binary_changed = replace_asset_ids_in_binary(entity.description_binary, duplicated_assets)
        if binary_changed:
            entity.description_binary = updated_binary
            update_fields.append("description_binary")

    return update_fields


def update_description(entity, duplicated_assets, tag):
    updated_html = replace_asset_ids(entity.description_html, tag, duplicated_assets)
    entity.description_html = updated_html
    entity.save(update_fields=["description_html", "description_stripped", "updated_at"], disable_auto_set_user=True)
    return updated_html


# Get the description binary and description from the live server
def sync_with_external_service(entity_name, description_html):
    try:
        data = {
            "description_html": description_html,
            "variant": "document" if entity_name == "PAGE" else "rich",
        }

        live_url = settings.LIVE_URL
        if not live_url:
            return {}

        url = normalize_url_path(f"{live_url}/convert-document/")

        response = requests.post(
            url,
            json=data,
            headers={"live-server-secret-key": settings.LIVE_SERVER_SECRET_KEY},
            timeout=30,
        )
        if response.status_code == 200:
            return response.json()
    except requests.RequestException as e:
        log_exception(e)
    return {}


def copy_assets(entity, entity_identifier, project_id, asset_ids, user_id):
    duplicated_assets = []
    workspace = entity.workspace
    storage = S3Storage()
    user = User.objects.get(pk=user_id)
    # Legacy page images carry no project_id; their page's link to the project stands in for it
    project_pages = ProjectPage.objects.filter(project_id=project_id).values("page_id")
    original_assets = FileAsset.objects.filter(
        Q(project_id=project_id) | Q(project_id__isnull=True, page_id__in=project_pages),
        workspace=workspace,
        id__in=asset_ids,
    )

    for original_asset in original_assets:
        # Copy only what the user may read, as on the asset routes; a skipped file keeps its src
        if not original_asset.is_project_accessible_to(user):
            continue
        destination_key = f"{workspace.id}/{uuid.uuid4().hex}-{original_asset.attributes.get('name')}"
        duplicated_asset = FileAsset.objects.create(
            attributes={
                "name": original_asset.attributes.get("name"),
                "type": original_asset.attributes.get("type"),
                "size": original_asset.attributes.get("size"),
            },
            asset=destination_key,
            size=original_asset.size,
            workspace=workspace,
            created_by_id=user_id,
            entity_type=original_asset.entity_type,
            project_id=project_id,
            storage_metadata=original_asset.storage_metadata,
            **get_entity_id_field(original_asset.entity_type, entity_identifier),
        )
        storage.copy_object(original_asset.asset, destination_key)
        duplicated_assets.append(
            {
                "new_asset_id": str(duplicated_asset.id),
                "old_asset_id": str(original_asset.id),
            }
        )
    if duplicated_assets:
        FileAsset.objects.filter(pk__in=[item["new_asset_id"] for item in duplicated_assets]).update(is_uploaded=True)

    return duplicated_assets


@shared_task
def copy_s3_objects_of_description_and_assets(entity_name, entity_identifier, project_id, slug, user_id):
    """
    Step 1: Extract asset ids from the description_html of the entity
    Step 2: Duplicate the assets
    Step 3: Update the description_html of the entity with the new asset ids (change the src of img tag)
    Step 4: Request the live server to generate the description_binary and description for the entity

    """
    try:
        model_class = {"PAGE": Page, "ISSUE": Issue}.get(entity_name)
        if not model_class:
            raise ValueError(f"Unsupported entity_name: {entity_name}")

        try:
            entity = model_class.objects.get(id=entity_identifier)
        except model_class.DoesNotExist:
            return

        initial_html = entity.description_html
        initial_json = entity.description_json
        initial_binary = bytes(entity.description_binary) if entity.description_binary is not None else None
        asset_ids = extract_asset_ids(entity.description_html, "image-component")

        duplicated_assets = copy_assets(entity, entity_identifier, project_id, asset_ids, user_id)

        with transaction.atomic():
            try:
                fresh_entity = model_class.objects.select_for_update().get(id=entity_identifier)
            except model_class.DoesNotExist:
                return

            html_edited_during_copy = (fresh_entity.description_html or "") != (initial_html or "")
            json_edited_during_copy = fresh_entity.description_json != initial_json

            update_fields = _apply_asset_id_replacements(fresh_entity, duplicated_assets, "image-component")
            if update_fields:
                update_fields.append("updated_at")
                fresh_entity.save(update_fields=update_fields, disable_auto_set_user=True)

            html_for_sync = fresh_entity.description_html
            json_before_sync = fresh_entity.description_json
            binary_before_sync = (
                bytes(fresh_entity.description_binary) if fresh_entity.description_binary is not None else None
            )

        # If a live editor tab wrote a Yjs binary or a client saved a JSON-only edit while
        # assets were copying, asset IDs were already swapped in-place above; converting the
        # older HTML would overwrite those edits or duplicate text on sync.
        if (binary_before_sync is not None and binary_before_sync != initial_binary) or (
            json_edited_during_copy and not html_edited_during_copy
        ):
            return

        max_sync_attempts = 2
        for _ in range(max_sync_attempts):
            external_data = sync_with_external_service(entity_name, html_for_sync)
            if not external_data:
                return

            with transaction.atomic():
                try:
                    fresh_entity = model_class.objects.select_for_update().get(id=entity_identifier)
                except model_class.DoesNotExist:
                    return

                current_binary = (
                    bytes(fresh_entity.description_binary) if fresh_entity.description_binary is not None else None
                )
                html_changed = (fresh_entity.description_html or "") != (html_for_sync or "")
                json_changed = fresh_entity.description_json != json_before_sync
                binary_changed = current_binary != binary_before_sync

                if not html_changed and not json_changed and not binary_changed:
                    update_fields = []
                    if "description_json" in external_data:
                        fresh_entity.description_json = external_data.get("description_json")
                        update_fields.append("description_json")
                    if external_data.get("description_binary") is not None:
                        fresh_entity.description_binary = base64.b64decode(external_data.get("description_binary"))
                        update_fields.append("description_binary")
                    if update_fields:
                        update_fields.append("updated_at")
                        fresh_entity.save(update_fields=update_fields, disable_auto_set_user=True)
                    return

                # The description was edited while sync_with_external_service was running;
                # preserve user edits and swap any remaining old asset IDs in-place.
                update_fields = _apply_asset_id_replacements(fresh_entity, duplicated_assets, "image-component")
                if update_fields:
                    update_fields.append("updated_at")
                    fresh_entity.save(update_fields=update_fields, disable_auto_set_user=True)

                if binary_changed or current_binary is not None or (json_changed and not html_changed):
                    return

                html_for_sync = fresh_entity.description_html
                json_before_sync = fresh_entity.description_json
                binary_before_sync = current_binary

        return
    except Exception as e:
        log_exception(e)
        return []
