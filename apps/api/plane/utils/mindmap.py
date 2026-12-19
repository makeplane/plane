# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tree rules for the project Mindmap.

The database only forbids duplicate ordered link pairs and self links. Everything else
(one root, same map, same project, no cycles, undirected links, soft-delete of a subtree)
is enforced here, so views stay thin.
"""

# Django imports
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

# Module imports
from plane.db.models import MindMapLink, MindMapNode, Module

# Sentinel for "argument not passed" (None is a meaningful value for parent_id and module_id).
UNSET = ...


class MindMapRuleError(ValueError):
    """Raised when an input breaks a mindmap rule. The message is safe to show to users."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _live_nodes(mindmap):
    return MindMapNode.objects.filter(mindmap=mindmap)


def _get_node(mindmap, node_id, error):
    try:
        node = _live_nodes(mindmap).filter(id=node_id).first()
    except (ValueError, TypeError, ValidationError):
        node = None
    if node is None:
        raise MindMapRuleError(error)
    return node


def _check_module(mindmap, module_id):
    """A bindable module is live, not archived and in the same project as the map."""
    try:
        found = Module.objects.filter(id=module_id, project_id=mindmap.project_id, archived_at__isnull=True).exists()
    except (ValueError, TypeError, ValidationError):
        found = False
    if not found:
        raise MindMapRuleError("This module is not available in this project.")


MAX_POSITION = 2**31 - 1  # the position column is a 4-byte integer


def _check_position(position):
    if isinstance(position, bool) or not isinstance(position, int) or not 0 <= position <= MAX_POSITION:
        raise MindMapRuleError("The position must be a whole number between 0 and 2147483647.")


def _next_position(mindmap, parent_id):
    last = _live_nodes(mindmap).filter(parent_id=parent_id).aggregate(last=Max("position"))["last"]
    return 0 if last is None else min(last + 1, MAX_POSITION)


def _descendant_ids(node):
    """Ids of every live descendant of node (not including node itself)."""
    visited = set()
    frontier = [node.id]
    while frontier:
        children = MindMapNode.objects.filter(parent_id__in=frontier).values_list("id", flat=True)
        frontier = [child for child in children if child not in visited and child != node.id]
        visited.update(frontier)
    return visited


def _new_node(mindmap, *, parent_id, text, module_id, position):
    return MindMapNode.objects.create(
        mindmap=mindmap,
        project_id=mindmap.project_id,
        workspace_id=mindmap.workspace_id,
        parent_id=parent_id,
        text=text,
        module_id=module_id,
        position=position,
    )


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------


def serialize_mindmap(mindmap) -> dict:
    nodes = list(_live_nodes(mindmap))

    # Look modules up through the unfiltered manager: a soft-deleted module keeps its FK
    # (the binding is DO_NOTHING, never cleared) and must be reported as unavailable.
    module_ids = {node.module_id for node in nodes if node.module_id}
    modules = {
        row["id"]: row for row in Module.all_objects.filter(id__in=module_ids).values("id", "deleted_at", "archived_at")
    }

    def is_unavailable(module_id):
        if module_id is None:
            return False
        row = modules.get(module_id)
        return row is None or row["deleted_at"] is not None or row["archived_at"] is not None

    serialized_nodes = []
    for node in nodes:
        unavailable = is_unavailable(node.module_id)
        serialized_nodes.append(
            {
                "id": node.id,
                "parent_id": node.parent_id,
                "text": node.text,
                "position": node.position,
                "module_id": None if unavailable else node.module_id,
                "module_unavailable": unavailable,
            }
        )

    links = [
        {"id": link.id, "source_id": link.source_id, "target_id": link.target_id, "label": link.label}
        for link in MindMapLink.objects.filter(mindmap=mindmap)
    ]

    return {"id": mindmap.id, "name": mindmap.name, "nodes": serialized_nodes, "links": links}


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


def create_node(mindmap, *, parent_id, text, module_id) -> MindMapNode:
    has_root = _live_nodes(mindmap).filter(parent__isnull=True).exists()

    if parent_id is None:
        if has_root:
            raise MindMapRuleError("This map already has a root node.")
    else:
        if not has_root:
            raise MindMapRuleError("The first node of a map must be the root.")
        _get_node(mindmap, parent_id, "The parent node is not in this map.")

    if module_id is not None:
        _check_module(mindmap, module_id)

    with transaction.atomic():
        return _new_node(
            mindmap,
            parent_id=parent_id,
            text=text,
            module_id=module_id,
            position=_next_position(mindmap, parent_id),
        )


def update_node(node, *, text=None, parent_id=UNSET, position=None, module_id=UNSET) -> MindMapNode:
    mindmap = node.mindmap

    if position is not None:
        _check_position(position)

    if parent_id is not UNSET and parent_id != node.parent_id:
        if node.parent_id is None:
            raise MindMapRuleError("The root node cannot be moved under another node.")
        if parent_id is None:
            raise MindMapRuleError("This map already has a root node.")
        if str(parent_id) == str(node.id):
            raise MindMapRuleError("A node cannot be moved under itself.")
        parent = _get_node(mindmap, parent_id, "The parent node is not in this map.")
        if parent.id in _descendant_ids(node):
            raise MindMapRuleError("A node cannot be moved under its own descendant.")
        node.parent_id = parent.id
        if position is None:
            position = _next_position(mindmap, parent.id)

    if module_id is not UNSET and module_id != node.module_id:
        if module_id is not None:
            _check_module(mindmap, module_id)
        node.module_id = module_id

    if text is not None:
        node.text = text
    if position is not None:
        node.position = position

    node.save()
    return node


def delete_node(node) -> None:
    """Soft-delete the node, its whole subtree and every link touching any of them."""
    ids = {node.id} | _descendant_ids(node)
    with transaction.atomic():
        now = timezone.now()
        MindMapLink.objects.filter(Q(source_id__in=ids) | Q(target_id__in=ids)).update(deleted_at=now)
        MindMapNode.objects.filter(id__in=ids).update(deleted_at=now)


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------


def create_link(mindmap, *, source_id, target_id, label) -> MindMapLink:
    if str(source_id) == str(target_id):
        raise MindMapRuleError("A node cannot be linked to itself.")

    source = _get_node(mindmap, source_id, "Both nodes must be in this map.")
    target = _get_node(mindmap, target_id, "Both nodes must be in this map.")

    exists = MindMapLink.objects.filter(
        Q(source_id=source.id, target_id=target.id) | Q(source_id=target.id, target_id=source.id)
    ).exists()
    if exists:
        raise MindMapRuleError("These nodes are already linked.")

    return MindMapLink.objects.create(
        mindmap=mindmap,
        project_id=mindmap.project_id,
        workspace_id=mindmap.workspace_id,
        source=source,
        target=target,
        label=label or "",
    )


# ---------------------------------------------------------------------------
# Fill from the module hierarchy
# ---------------------------------------------------------------------------


def fill_from_modules(mindmap) -> int:
    """Add a bound node for every live, non-archived module not yet bound in this map.

    Top-level modules (no live parent) go under the root; child modules keep the
    Module.parent shape. Returns the number of bound nodes added.
    """
    with transaction.atomic():
        root = _live_nodes(mindmap).filter(parent__isnull=True).first()
        if root is None:
            root = _new_node(mindmap, parent_id=None, text=mindmap.name, module_id=None, position=0)

        modules = list(Module.objects.filter(project_id=mindmap.project_id, archived_at__isnull=True))
        live_ids = {module.id for module in modules}

        node_by_module = {node.module_id: node for node in _live_nodes(mindmap).filter(module_id__isnull=False)}
        pending = [module for module in modules if module.id not in node_by_module]
        added = 0

        while pending:
            placed = []
            for module in pending:
                if module.parent_id is None or module.parent_id not in live_ids:
                    parent_node = root
                elif module.parent_id in node_by_module:
                    parent_node = node_by_module[module.parent_id]
                else:
                    continue  # parent module not placed yet, retry next pass
                node_by_module[module.id] = _new_node(
                    mindmap,
                    parent_id=parent_node.id,
                    text=module.name,
                    module_id=module.id,
                    position=_next_position(mindmap, parent_node.id),
                )
                placed.append(module)
            if not placed:
                # A cycle in Module.parent: hang what is left directly under the root.
                for module in pending:
                    node_by_module[module.id] = _new_node(
                        mindmap,
                        parent_id=root.id,
                        text=module.name,
                        module_id=module.id,
                        position=_next_position(mindmap, root.id),
                    )
                    placed.append(module)
            added += len(placed)
            pending = [module for module in pending if module not in placed]

        return added
