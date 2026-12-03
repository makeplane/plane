# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging
import uuid

# Django imports
from django.db import transaction
from django.utils import timezone

# Third-party imports
from bs4 import BeautifulSoup

# App imports
from celery import shared_task
from plane.db.models import Page, PageLog
from plane.utils.exception_logger import log_exception

logger = logging.getLogger("plane.worker")

COMPONENT_MAP = {
    "mention-component": {
        "attributes": ["id", "entity_identifier", "entity_name", "entity_type"],
        "extract": lambda m: {
            "entity_name": m.get("entity_name"),
            "entity_type": None,
            "entity_identifier": m.get("entity_identifier"),
        },
    },
    "image-component": {
        "attributes": ["id", "src"],
        "extract": lambda m: {
            "entity_name": "image",
            "entity_type": None,
            "entity_identifier": m.get("src"),
        },
    },
}

component_map = {
    **COMPONENT_MAP,
}


def extract_all_components(description_html):
    """
    Extracts all component types from the HTML value in a single pass.
    Returns a dict mapping component_type -> list of extracted entities.
    """
    try:
        if not description_html:
            return {component: [] for component in component_map.keys()}

        soup = BeautifulSoup(description_html, "html.parser")
        results = {}

        for component, config in component_map.items():
            attributes = config.get("attributes", ["id"])
            component_tags = soup.find_all(component)

            entities = []
            for tag in component_tags:
                entity = {attr: tag.get(attr) for attr in attributes}
                entities.append(entity)

            results[component] = entities

        return results

    except Exception:
        return {component: [] for component in component_map.keys()}


def to_uuid(value):
    """
    Returns value as a UUID, or None if it is not a valid UUID.
    """
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def get_entity_details(component: str, mention: dict):
    """
    Normalizes mention attributes into entity_name, entity_type, entity_identifier.
    """
    config = component_map.get(component)
    if not config:
        return {"entity_name": None, "entity_type": None, "entity_identifier": None}
    return config["extract"](mention)


@shared_task
def page_transaction(new_description_html, old_description_html, page_id):
    """
    Tracks changes in page content (mentions, embeds, etc.)
    and logs them in PageLog for audit and reference.
    """
    try:
        # Sync to the page's current saved HTML rather than the queued diff, so
        # duplicate or out-of-order task runs converge; the row lock serializes runs per page
        with transaction.atomic():
            page = Page.objects.select_for_update().get(pk=page_id)

            existing_ids = set(
                PageLog.objects.filter(page_id=page_id).values_list("transaction", flat=True)
            )

            # Extract all components in a single pass (optimized)
            current_components = extract_all_components(page.description_html)

            new_transactions = []
            current_ids = set()

            for component in component_map.keys():
                for mention in current_components[component]:
                    # PageLog.transaction is a UUIDField, so compare as UUIDs
                    mention_id = to_uuid(mention.get("id"))
                    if not mention_id:
                        continue
                    current_ids.add(mention_id)
                    if mention_id in existing_ids:
                        continue

                    details = get_entity_details(component, mention)
                    current_time = timezone.now()

                    new_transactions.append(
                        PageLog(
                            transaction=mention_id,
                            page_id=page_id,
                            # Non UUID values (e.g. external image URLs) are stored as null
                            entity_identifier=to_uuid(details["entity_identifier"]),
                            entity_name=details["entity_name"],
                            entity_type=details["entity_type"],
                            workspace_id=page.workspace_id,
                            created_at=current_time,
                            updated_at=current_time,
                        )
                    )

            deleted_transaction_ids = existing_ids - current_ids

            # Bulk insert and cleanup
            if new_transactions:
                PageLog.objects.bulk_create(new_transactions, batch_size=50, ignore_conflicts=True)

            if deleted_transaction_ids:
                PageLog.objects.filter(page_id=page_id, transaction__in=deleted_transaction_ids).delete()

    except Page.DoesNotExist:
        return
    except Exception as e:
        log_exception(e)
        return
