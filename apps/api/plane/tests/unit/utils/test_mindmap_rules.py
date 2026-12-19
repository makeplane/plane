# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest import mock

import pytest
from django.utils import timezone

from plane.bgtasks.deletion_task import soft_delete_related_objects

from plane.db.models import MindMap, MindMapLink, MindMapNode, Module, Project, Workspace
from plane.utils.mindmap import (
    MindMapRuleError,
    create_link,
    create_node,
    delete_node,
    fill_from_modules,
    serialize_mindmap,
    update_node,
)


@pytest.fixture
def workspace(create_user):
    return Workspace.objects.create(name="Test Workspace", slug="test-workspace", owner=create_user)


@pytest.fixture
def project(workspace, create_user):
    return Project.objects.create(name="Test Project", identifier="TP", workspace=workspace, created_by=create_user)


@pytest.fixture
def other_project(workspace, create_user):
    return Project.objects.create(name="Other Project", identifier="OP", workspace=workspace, created_by=create_user)


@pytest.fixture
def mindmap(project):
    return MindMap.objects.create(name="Root map", project=project, workspace=project.workspace)


@pytest.fixture
def other_mindmap(project):
    return MindMap.objects.create(name="Second map", project=project, workspace=project.workspace)


def make_module(project, name, **extra):
    return Module.objects.create(name=name, project=project, workspace=project.workspace, **extra)


@pytest.fixture
def module(project):
    return make_module(project, "Billing module")


@pytest.fixture
def tree(mindmap):
    """root -> a -> b, root -> c"""
    root = create_node(mindmap, parent_id=None, text="root", module_id=None)
    a = create_node(mindmap, parent_id=root.id, text="a", module_id=None)
    b = create_node(mindmap, parent_id=a.id, text="b", module_id=None)
    c = create_node(mindmap, parent_id=root.id, text="c", module_id=None)
    return {"root": root, "a": a, "b": b, "c": c}


@pytest.mark.unit
@pytest.mark.django_db
class TestCreateNode:
    def test_first_node_is_root(self, mindmap):
        root = create_node(mindmap, parent_id=None, text="root", module_id=None)

        assert root.parent_id is None
        assert root.position == 0
        assert root.project_id == mindmap.project_id
        assert root.workspace_id == mindmap.workspace_id

    def test_second_root_refused(self, mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id=None, text="another root", module_id=None)

    def test_first_node_with_parent_refused(self, mindmap, other_mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_node(other_mindmap, parent_id=tree["root"].id, text="x", module_id=None)

    def test_parent_in_other_map_refused(self, other_mindmap, tree):
        create_node(other_mindmap, parent_id=None, text="root2", module_id=None)

        with pytest.raises(MindMapRuleError):
            create_node(other_mindmap, parent_id=tree["a"].id, text="x", module_id=None)

    def test_missing_parent_refused_when_root_exists(self, mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id="00000000-0000-0000-0000-000000000000", text="x", module_id=None)

    def test_position_is_next_free_sibling_index(self, mindmap, tree):
        d = create_node(mindmap, parent_id=tree["root"].id, text="d", module_id=None)

        assert [tree["a"].position, tree["c"].position, d.position] == [0, 1, 2]

    def test_bind_live_module(self, mindmap, module):
        root = create_node(mindmap, parent_id=None, text="root", module_id=module.id)

        assert root.module_id == module.id

    def test_foreign_project_module_refused(self, mindmap, other_project):
        foreign = make_module(other_project, "Foreign")

        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id=None, text="root", module_id=foreign.id)

    def test_archived_module_refused(self, mindmap, project):
        archived = make_module(project, "Old", archived_at=timezone.now())

        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id=None, text="root", module_id=archived.id)

    def test_soft_deleted_module_refused(self, mindmap, project):
        gone = make_module(project, "Gone")
        gone.delete()

        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id=None, text="root", module_id=gone.id)


@pytest.mark.unit
@pytest.mark.django_db
class TestUpdateNode:
    def test_update_text(self, tree):
        node = update_node(tree["a"], text="renamed")

        node.refresh_from_db()
        assert node.text == "renamed"

    def test_move_to_new_parent(self, tree):
        node = update_node(tree["b"], parent_id=tree["c"].id)

        node.refresh_from_db()
        assert node.parent_id == tree["c"].id

    @pytest.mark.parametrize("bad", [2**31, 9999999999, -1, "3", 1.5, True])
    def test_invalid_position_refused(self, tree, bad):
        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], position=bad)

    def test_move_under_soft_deleted_parent_refused(self, tree):
        delete_node(tree["c"])

        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], parent_id=tree["c"].id)

    def test_move_sets_position(self, tree):
        node = update_node(tree["a"], position=5)

        node.refresh_from_db()
        assert node.position == 5

    def test_cycle_move_refused(self, tree):
        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], parent_id=tree["b"].id)

        tree["a"].refresh_from_db()
        assert tree["a"].parent_id == tree["root"].id

    def test_move_under_self_refused(self, tree):
        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], parent_id=tree["a"].id)

    def test_root_cannot_get_parent(self, tree):
        with pytest.raises(MindMapRuleError):
            update_node(tree["root"], parent_id=tree["a"].id)

    def test_non_root_cannot_become_second_root(self, tree):
        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], parent_id=None)

    def test_parent_in_other_map_refused(self, other_mindmap, tree):
        other_root = create_node(other_mindmap, parent_id=None, text="root2", module_id=None)

        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], parent_id=other_root.id)

    def test_bind_and_unbind_module(self, tree, module):
        node = update_node(tree["a"], module_id=module.id)
        assert node.module_id == module.id

        node = update_node(tree["a"], module_id=None)
        node.refresh_from_db()
        assert node.module_id is None

    def test_foreign_project_module_refused_on_update(self, tree, other_project):
        foreign = make_module(other_project, "Foreign")

        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], module_id=foreign.id)

    def test_untouched_module_survives_update(self, tree, module):
        update_node(tree["a"], module_id=module.id)
        node = update_node(tree["a"], text="x")

        assert node.module_id == module.id


@pytest.mark.unit
@pytest.mark.django_db
class TestDeleteNode:
    def test_delete_node_removes_subtree_and_links(self, mindmap, tree):
        link_inside = create_link(mindmap, source_id=tree["a"].id, target_id=tree["b"].id, label="")
        link_touching = create_link(mindmap, source_id=tree["c"].id, target_id=tree["b"].id, label="x")
        link_outside = create_link(mindmap, source_id=tree["root"].id, target_id=tree["c"].id, label="")

        delete_node(tree["a"])

        live_nodes = set(MindMapNode.objects.filter(mindmap=mindmap).values_list("id", flat=True))
        assert live_nodes == {tree["root"].id, tree["c"].id}
        live_links = set(MindMapLink.objects.filter(mindmap=mindmap).values_list("id", flat=True))
        assert live_links == {link_outside.id}
        # Soft deleted: rows are still there for the audit trail.
        assert MindMapNode.all_objects.filter(id=tree["b"].id, deleted_at__isnull=False).exists()
        gone = MindMapLink.all_objects.filter(id__in=[link_inside.id, link_touching.id], deleted_at__isnull=False)
        assert gone.count() == 2

    def test_delete_root_leaves_empty_map(self, mindmap, tree):
        delete_node(tree["root"])

        assert not MindMapNode.objects.filter(mindmap=mindmap).exists()
        assert serialize_mindmap(mindmap)["nodes"] == []
        # A fresh root can be created again.
        create_node(mindmap, parent_id=None, text="new root", module_id=None)


@pytest.mark.unit
@pytest.mark.django_db
class TestLinks:
    def test_create_link(self, mindmap, tree):
        link = create_link(mindmap, source_id=tree["a"].id, target_id=tree["c"].id, label="depends")

        assert (link.source_id, link.target_id, link.label) == (tree["a"].id, tree["c"].id, "depends")
        assert link.project_id == mindmap.project_id

    def test_self_link_refused(self, mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_link(mindmap, source_id=tree["a"].id, target_id=tree["a"].id, label="")

    def test_duplicate_link_refused(self, mindmap, tree):
        create_link(mindmap, source_id=tree["a"].id, target_id=tree["c"].id, label="")

        with pytest.raises(MindMapRuleError):
            create_link(mindmap, source_id=tree["a"].id, target_id=tree["c"].id, label="")

    def test_reverse_link_refused(self, mindmap, tree):
        create_link(mindmap, source_id=tree["a"].id, target_id=tree["c"].id, label="")

        with pytest.raises(MindMapRuleError):
            create_link(mindmap, source_id=tree["c"].id, target_id=tree["a"].id, label="")

    def test_link_across_maps_refused(self, mindmap, other_mindmap, tree):
        other_root = create_node(other_mindmap, parent_id=None, text="root2", module_id=None)

        with pytest.raises(MindMapRuleError):
            create_link(mindmap, source_id=tree["a"].id, target_id=other_root.id, label="")

    def test_link_may_be_recreated_after_delete(self, mindmap, tree):
        link = create_link(mindmap, source_id=tree["a"].id, target_id=tree["c"].id, label="")
        link.delete()

        create_link(mindmap, source_id=tree["c"].id, target_id=tree["a"].id, label="")


@pytest.mark.unit
@pytest.mark.django_db
class TestSerialize:
    def test_shape(self, mindmap, tree, module):
        update_node(tree["a"], module_id=module.id)
        link = create_link(mindmap, source_id=tree["a"].id, target_id=tree["c"].id, label="l")

        data = serialize_mindmap(mindmap)

        assert data["id"] == mindmap.id
        assert data["name"] == "Root map"
        by_text = {n["text"]: n for n in data["nodes"]}
        assert set(by_text["a"]) == {"id", "parent_id", "text", "position", "module_id", "module_unavailable"}
        assert by_text["a"]["module_id"] == module.id
        assert by_text["a"]["module_unavailable"] is False
        assert by_text["root"]["parent_id"] is None
        assert by_text["root"]["module_id"] is None
        assert by_text["root"]["module_unavailable"] is False
        assert data["links"] == [{"id": link.id, "source_id": tree["a"].id, "target_id": tree["c"].id, "label": "l"}]

    def test_unavailable_module_hides_name_and_id(self, mindmap, tree, module):
        update_node(tree["a"], module_id=module.id)
        module.delete()  # soft delete, deletion task mocked out (the next test runs it for real)

        node = next(n for n in serialize_mindmap(mindmap)["nodes"] if n["text"] == "a")

        assert node["module_id"] is None
        assert node["module_unavailable"] is True
        assert "name" not in node
        assert "Billing module" not in str(serialize_mindmap(mindmap))

    def test_soft_deleted_module_unavailable_after_the_deletion_task_runs(self, mindmap, tree, module):
        """Production runs soft_delete_related_objects after a soft delete. It must not clear the binding."""
        update_node(tree["a"], module_id=module.id)

        with mock.patch(
            "plane.db.mixins.soft_delete_related_objects.delay", side_effect=soft_delete_related_objects
        ) as task:
            module.delete()

        assert task.called
        node = next(n for n in serialize_mindmap(mindmap)["nodes"] if n["text"] == "a")
        assert node["module_id"] is None
        assert node["module_unavailable"] is True
        assert MindMapNode.objects.get(pk=tree["a"].pk).module_id == module.id

    def test_archived_module_is_unavailable(self, mindmap, tree, module):
        update_node(tree["a"], module_id=module.id)
        module.archived_at = timezone.now()
        module.save()

        node = next(n for n in serialize_mindmap(mindmap)["nodes"] if n["text"] == "a")

        assert node["module_id"] is None
        assert node["module_unavailable"] is True

    def test_hard_deleted_module_is_unavailable(self, mindmap, tree, module):
        update_node(tree["a"], module_id=module.id)
        module.delete(soft=False)

        node = next(n for n in serialize_mindmap(mindmap)["nodes"] if n["text"] == "a")

        assert node["module_id"] is None
        assert node["module_unavailable"] is True

    def test_excludes_deleted_nodes(self, mindmap, tree):
        delete_node(tree["a"])

        texts = {n["text"] for n in serialize_mindmap(mindmap)["nodes"]}
        assert texts == {"root", "c"}


@pytest.mark.unit
@pytest.mark.django_db
class TestFillFromModules:
    def test_creates_root_and_attaches_top_level(self, mindmap, project):
        parent = make_module(project, "Parent")
        child = make_module(project, "Child", parent=parent)
        solo = make_module(project, "Solo")

        added = fill_from_modules(mindmap)

        assert added == 3
        nodes = {n.module_id: n for n in MindMapNode.objects.filter(mindmap=mindmap)}
        root = next(n for n in nodes.values() if n.parent_id is None)
        assert root.module_id is None
        assert nodes[parent.id].parent_id == root.id
        assert nodes[solo.id].parent_id == root.id
        assert nodes[child.id].parent_id == nodes[parent.id].id

    def test_attaches_under_existing_root(self, mindmap, tree, project):
        make_module(project, "Solo")

        assert fill_from_modules(mindmap) == 1

        assert MindMapNode.objects.filter(mindmap=mindmap, parent__isnull=True).count() == 1
        node = MindMapNode.objects.get(mindmap=mindmap, module__name="Solo")
        assert node.parent_id == tree["root"].id

    def test_fill_twice_adds_nothing_second_time(self, mindmap, project):
        make_module(project, "One")
        make_module(project, "Two")

        assert fill_from_modules(mindmap) == 2
        count = MindMapNode.objects.filter(mindmap=mindmap).count()

        assert fill_from_modules(mindmap) == 0
        assert MindMapNode.objects.filter(mindmap=mindmap).count() == count

    def test_fill_skips_archived_module(self, mindmap, project):
        make_module(project, "Old", archived_at=timezone.now())
        live = make_module(project, "Live")

        assert fill_from_modules(mindmap) == 1
        bound = MindMapNode.objects.filter(mindmap=mindmap, module__isnull=False)
        assert list(bound.values_list("module_id", flat=True)) == [live.id]

    def test_fill_skips_deleted_module(self, mindmap, project):
        gone = make_module(project, "Gone")
        gone.delete()
        make_module(project, "Live")

        assert fill_from_modules(mindmap) == 1

    def test_fill_skips_other_project_modules(self, mindmap, other_project):
        make_module(other_project, "Foreign")

        assert fill_from_modules(mindmap) == 0

    def test_child_of_archived_parent_attaches_under_root(self, mindmap, project):
        parent = make_module(project, "Old parent", archived_at=timezone.now())
        child = make_module(project, "Child", parent=parent)

        assert fill_from_modules(mindmap) == 1

        root = MindMapNode.objects.get(mindmap=mindmap, parent__isnull=True)
        assert MindMapNode.objects.get(mindmap=mindmap, module=child).parent_id == root.id

    def test_new_child_goes_under_already_bound_parent(self, mindmap, tree, project):
        parent = make_module(project, "Parent")
        update_node(tree["a"], module_id=parent.id)
        child = make_module(project, "Child", parent=parent)

        assert fill_from_modules(mindmap) == 1

        assert MindMapNode.objects.get(mindmap=mindmap, module=child).parent_id == tree["a"].id


@pytest.mark.unit
@pytest.mark.django_db
class TestMalformedIds:
    def test_create_node_malformed_parent_id(self, mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id="abc", text="x", module_id=None)

    def test_create_node_malformed_module_id(self, mindmap):
        with pytest.raises(MindMapRuleError):
            create_node(mindmap, parent_id=None, text="x", module_id="abc")

    def test_update_node_malformed_parent_id(self, tree):
        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], parent_id="abc")

    def test_update_node_malformed_module_id(self, tree):
        with pytest.raises(MindMapRuleError):
            update_node(tree["a"], module_id="abc")

    def test_create_link_malformed_source_id(self, mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_link(mindmap, source_id="abc", target_id=tree["a"].id, label="")

    def test_create_link_malformed_target_id(self, mindmap, tree):
        with pytest.raises(MindMapRuleError):
            create_link(mindmap, source_id=tree["a"].id, target_id="abc", label="")
