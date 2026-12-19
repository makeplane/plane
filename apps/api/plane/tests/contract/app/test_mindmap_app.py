# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The project Mindmap over the API: maps, nodes, links, fill, roles, scope and the plan gate."""

from unittest import mock


import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import FEATURE_NOT_IN_PLAN_CODE, PROJECT_MINDMAP_FLAG_CODE
from plane.db.models import MindMap, MindMapLink, MindMapNode, Module, Project, ProjectMember


@pytest.fixture(autouse=True)
def quiet_tasks():
    with mock.patch("plane.bgtasks.deletion_task.soft_delete_related_objects.delay"):
        yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Map", identifier="MAP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def _base(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/mindmaps/"


def _map_url(project, mindmap):
    return f"{_base(project)}{mindmap.id}/"


def _make_map(project, name="Plan"):
    return MindMap.objects.create(name=name, project=project, workspace=project.workspace)


def _make_node(mindmap, text="n", parent=None, position=0, module=None):
    return MindMapNode.objects.create(
        mindmap=mindmap,
        project=mindmap.project,
        workspace=mindmap.workspace,
        parent=parent,
        text=text,
        position=position,
        module=module,
    )


@pytest.mark.contract
@pytest.mark.django_db
def test_create_and_retrieve_map(session_client, project):
    created = session_client.post(_base(project), {"name": "Roadmap"}, format="json")
    assert created.status_code == status.HTTP_201_CREATED, created.data
    assert created.data["name"] == "Roadmap"
    assert created.data["nodes"] == [] and created.data["links"] == []

    listed = session_client.get(_base(project))
    assert listed.status_code == status.HTTP_200_OK
    assert [{"id": str(row["id"]), "name": row["name"]} for row in listed.data] == [
        {"id": str(created.data["id"]), "name": "Roadmap"}
    ]

    mindmap = MindMap.objects.get(pk=created.data["id"])
    detail = session_client.get(_map_url(project, mindmap))
    assert detail.status_code == status.HTTP_200_OK
    assert detail.data["name"] == "Roadmap"

    renamed = session_client.patch(_map_url(project, mindmap), {"name": "Renamed"}, format="json")
    assert renamed.status_code == status.HTTP_200_OK
    assert renamed.data["name"] == "Renamed"

    assert session_client.delete(_map_url(project, mindmap)).status_code == status.HTTP_204_NO_CONTENT
    assert session_client.get(_map_url(project, mindmap)).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
@pytest.mark.django_db
def test_node_crud_and_subtree_delete(session_client, project):
    mindmap = _make_map(project)
    nodes_url = _map_url(project, mindmap) + "nodes/"

    root = session_client.post(nodes_url, {"parent_id": None, "text": "root"}, format="json")
    assert root.status_code == status.HTTP_201_CREATED, root.data
    second_root = session_client.post(nodes_url, {"parent_id": None, "text": "again"}, format="json")
    assert second_root.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in second_root.data

    child = session_client.post(nodes_url, {"parent_id": str(root.data["id"]), "text": "child"}, format="json")
    grand = session_client.post(nodes_url, {"parent_id": str(child.data["id"]), "text": "grand"}, format="json")
    assert child.status_code == grand.status_code == status.HTTP_201_CREATED

    child_url = f"{nodes_url}{child.data['id']}/"
    renamed = session_client.patch(child_url, {"text": "renamed"}, format="json")
    assert renamed.status_code == status.HTTP_200_OK
    assert renamed.data["text"] == "renamed"

    # moving a node under its own descendant is refused and leaves the tree unchanged
    cycle = session_client.patch(child_url, {"parent_id": str(grand.data["id"])}, format="json")
    assert cycle.status_code == status.HTTP_400_BAD_REQUEST
    assert str(MindMapNode.objects.get(pk=child.data["id"]).parent_id) == str(root.data["id"])

    assert session_client.delete(child_url).status_code == status.HTTP_204_NO_CONTENT
    remaining = session_client.get(_map_url(project, mindmap)).data["nodes"]
    assert [str(node["id"]) for node in remaining] == [str(root.data["id"])]


@pytest.mark.contract
@pytest.mark.django_db
def test_bind_module_and_unavailable_flag(session_client, project):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    module = Module.objects.create(name="Auth", project=project)
    nodes_url = _map_url(project, mindmap) + "nodes/"

    created = session_client.post(
        nodes_url, {"parent_id": str(root.id), "text": "auth", "module_id": str(module.id)}, format="json"
    )
    assert created.status_code == status.HTTP_201_CREATED, created.data
    assert str(created.data["module_id"]) == str(module.id)
    assert created.data["module_unavailable"] is False

    other = Project.objects.create(name="Other", identifier="OTH", workspace=project.workspace)
    foreign = Module.objects.create(name="Foreign", project=other)
    refused = session_client.post(
        nodes_url, {"parent_id": str(root.id), "text": "x", "module_id": str(foreign.id)}, format="json"
    )
    assert refused.status_code == status.HTTP_400_BAD_REQUEST

    module.delete()
    data = session_client.get(_map_url(project, mindmap)).data
    node = next(row for row in data["nodes"] if str(row["id"]) == str(created.data["id"]))
    assert node["module_unavailable"] is True
    assert node["module_id"] is None


@pytest.mark.contract
@pytest.mark.django_db
def test_link_label_edit_and_delete(session_client, project):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    a = _make_node(mindmap, "a", parent=root)
    b = _make_node(mindmap, "b", parent=root, position=1)
    links_url = _map_url(project, mindmap) + "links/"

    created = session_client.post(
        links_url, {"source_id": str(a.id), "target_id": str(b.id), "label": "blocks"}, format="json"
    )
    assert created.status_code == status.HTTP_201_CREATED, created.data
    assert created.data["label"] == "blocks"

    reverse = session_client.post(links_url, {"source_id": str(b.id), "target_id": str(a.id)}, format="json")
    assert reverse.status_code == status.HTTP_400_BAD_REQUEST
    selfie = session_client.post(links_url, {"source_id": str(a.id), "target_id": str(a.id)}, format="json")
    assert selfie.status_code == status.HTTP_400_BAD_REQUEST

    link_url = f"{links_url}{created.data['id']}/"
    edited = session_client.patch(link_url, {"label": "depends on"}, format="json")
    assert edited.status_code == status.HTTP_200_OK
    assert edited.data["label"] == "depends on"

    assert session_client.delete(link_url).status_code == status.HTTP_204_NO_CONTENT
    assert MindMapLink.objects.filter(mindmap=mindmap).count() == 0

    # deleting a node removes its links
    session_client.post(links_url, {"source_id": str(a.id), "target_id": str(b.id)}, format="json")
    assert MindMapLink.objects.filter(mindmap=mindmap).count() == 1
    assert (
        session_client.delete(_map_url(project, mindmap) + f"nodes/{a.id}/").status_code == status.HTTP_204_NO_CONTENT
    )
    assert MindMapLink.objects.filter(mindmap=mindmap).count() == 0


@pytest.mark.contract
@pytest.mark.django_db
def test_fill_endpoint_idempotent(session_client, project):
    mindmap = _make_map(project)
    Module.objects.create(name="One", project=project)
    Module.objects.create(name="Two", project=project)
    url = _map_url(project, mindmap) + "fill-from-modules/"

    first = session_client.post(url)
    assert first.status_code == status.HTTP_200_OK, first.data
    assert first.data["added"] == 2
    assert len(first.data["mindmap"]["nodes"]) == 3  # root + 2 modules

    second = session_client.post(url)
    assert second.status_code == status.HTTP_200_OK
    assert second.data["added"] == 0
    assert len(second.data["mindmap"]["nodes"]) == 3


@pytest.mark.contract
@pytest.mark.django_db
def test_flag_off_plan_is_403(session_client, project):
    mindmap = _make_map(project)
    FeatureFlag.objects.update_or_create(
        code=PROJECT_MINDMAP_FLAG_CODE, defaults={"name": "mindmap", "is_active": True}
    )

    responses = [
        session_client.get(_base(project)),
        session_client.post(_base(project), {"name": "x"}, format="json"),
        session_client.get(_map_url(project, mindmap)),
        session_client.post(_map_url(project, mindmap) + "nodes/", {"parent_id": None, "text": "r"}, format="json"),
        session_client.post(_map_url(project, mindmap) + "fill-from-modules/"),
    ]
    for response in responses:
        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
        assert response.data["code"] == FEATURE_NOT_IN_PLAN_CODE
    assert MindMapNode.objects.count() == 0


@pytest.mark.contract
@pytest.mark.django_db
def test_guest_can_read_not_write(session_client, project, create_user):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    ProjectMember.objects.filter(project=project, member=create_user).update(role=5)

    assert session_client.get(_base(project)).status_code == status.HTTP_200_OK
    assert session_client.get(_map_url(project, mindmap)).status_code == status.HTTP_200_OK

    writes = [
        session_client.post(_base(project), {"name": "x"}, format="json"),
        session_client.patch(_map_url(project, mindmap), {"name": "x"}, format="json"),
        session_client.delete(_map_url(project, mindmap)),
        session_client.post(
            _map_url(project, mindmap) + "nodes/", {"parent_id": str(root.id), "text": "x"}, format="json"
        ),
        session_client.delete(_map_url(project, mindmap) + f"nodes/{root.id}/"),
        session_client.post(_map_url(project, mindmap) + "fill-from-modules/"),
    ]
    for response in writes:
        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert MindMapNode.objects.filter(mindmap=mindmap).count() == 1
    assert MindMap.objects.filter(project=project).count() == 1


@pytest.mark.contract
@pytest.mark.django_db
def test_other_project_map_is_404(session_client, project, workspace, create_user):
    other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=other, member=create_user, workspace=workspace, role=20)
    foreign_map = _make_map(other, "foreign")
    foreign_node = _make_node(foreign_map, "root")
    own_map = _make_map(project, "own")
    own_node = _make_node(own_map, "root")

    assert session_client.get(_map_url(project, foreign_map)).status_code == status.HTTP_404_NOT_FOUND
    assert session_client.patch(_map_url(project, foreign_map), {"name": "x"}, format="json").status_code == 404
    assert session_client.delete(_map_url(project, foreign_map)).status_code == status.HTTP_404_NOT_FOUND
    assert session_client.post(_map_url(project, foreign_map) + "fill-from-modules/").status_code == 404
    assert (
        session_client.post(
            _map_url(project, foreign_map) + "nodes/", {"parent_id": str(foreign_node.id), "text": "x"}, format="json"
        ).status_code
        == 404
    )
    # a node of another map addressed through our own map is 404 too
    assert (
        session_client.patch(
            _map_url(project, own_map) + f"nodes/{foreign_node.id}/", {"text": "x"}, format="json"
        ).status_code
        == 404
    )
    assert session_client.delete(_map_url(project, own_map) + f"nodes/{foreign_node.id}/").status_code == 404
    assert MindMapNode.objects.filter(pk=foreign_node.pk).exists()
    assert MindMapNode.objects.filter(pk=own_node.pk).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_non_object_body_is_400(session_client, project):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")

    posted = session_client.post(_base(project), data=[1], format="json")
    assert posted.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in posted.data

    patched = session_client.patch(_map_url(project, mindmap) + f"nodes/{root.id}/", data=[1], format="json")
    assert patched.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in patched.data

    # requests without a body are unaffected
    assert session_client.get(_map_url(project, mindmap)).status_code == status.HTTP_200_OK
    fill = session_client.post(_map_url(project, mindmap) + "fill-from-modules/")
    assert fill.status_code == status.HTTP_200_OK


def _locking_selects(queries):
    return [q["sql"] for q in queries if "FOR UPDATE" in q["sql"]]


@pytest.mark.contract
@pytest.mark.django_db
def test_mutations_lock_only_the_map_row(session_client, project):
    """Every mutating node/link/fill handler takes FOR UPDATE on the map row alone (not the workspace)."""
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    a = _make_node(mindmap, "a", parent=root)
    b = _make_node(mindmap, "b", parent=root, position=1)
    base = _map_url(project, mindmap)
    calls = [
        lambda: session_client.post(base + "nodes/", {"parent_id": str(root.id), "text": "x"}, format="json"),
        lambda: session_client.patch(f"{base}nodes/{a.id}/", {"text": "y"}, format="json"),
        lambda: session_client.post(base + "links/", {"source_id": str(a.id), "target_id": str(b.id)}, format="json"),
        lambda: session_client.delete(f"{base}nodes/{b.id}/"),
        lambda: session_client.post(base + "fill-from-modules/"),
    ]
    for call in calls:
        with CaptureQueriesContext(connection) as ctx:
            response = call()
        assert response.status_code < 300, response.data
        locks = _locking_selects(ctx.captured_queries)
        assert locks, "handler did not lock the map row"
        assert all('OF "mindmaps"' in sql for sql in locks), locks


@pytest.mark.contract
@pytest.mark.django_db
def test_move_under_soft_deleted_parent_refused(session_client, project):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    a = _make_node(mindmap, "a", parent=root)
    gone = _make_node(mindmap, "gone", parent=root, position=1)
    base = _map_url(project, mindmap)
    assert session_client.delete(f"{base}nodes/{gone.id}/").status_code == status.HTTP_204_NO_CONTENT

    moved = session_client.patch(f"{base}nodes/{a.id}/", {"parent_id": str(gone.id)}, format="json")
    created = session_client.post(base + "nodes/", {"parent_id": str(gone.id), "text": "x"}, format="json")

    assert moved.status_code == status.HTTP_400_BAD_REQUEST
    assert created.status_code == status.HTTP_400_BAD_REQUEST
    assert MindMapNode.objects.get(pk=a.pk).parent_id == root.id


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("bad", [9999999999, 2**31, -1, "3", 1.5, True, [1]])
def test_invalid_position_is_400_not_500(session_client, project, bad):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    a = _make_node(mindmap, "a", parent=root, position=4)

    response = session_client.patch(_map_url(project, mindmap) + f"nodes/{a.id}/", {"position": bad}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "error" in response.data
    assert MindMapNode.objects.get(pk=a.pk).position == 4


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("good", [0, 7, 2**31 - 1])
def test_valid_position_is_saved(session_client, project, good):
    mindmap = _make_map(project)
    root = _make_node(mindmap, "root")
    a = _make_node(mindmap, "a", parent=root)

    response = session_client.patch(_map_url(project, mindmap) + f"nodes/{a.id}/", {"position": good}, format="json")

    assert response.status_code == status.HTTP_200_OK, response.data
    assert MindMapNode.objects.get(pk=a.pk).position == good
