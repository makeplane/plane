# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.db import IntegrityError, transaction

from plane.db.models import Module, MindMap, MindMapLink, MindMapNode, Project, Workspace


@pytest.fixture
def workspace(create_user):
    return Workspace.objects.create(name="Test Workspace", slug="test-workspace", owner=create_user)


@pytest.fixture
def project(workspace, create_user):
    return Project.objects.create(name="Test Project", identifier="TP", workspace=workspace, created_by=create_user)


@pytest.fixture
def mindmap(project):
    return MindMap.objects.create(name="Root map", project=project, workspace=project.workspace)


@pytest.fixture
def module(project):
    return Module.objects.create(name="Billing module", project=project, workspace=project.workspace)


@pytest.mark.unit
class TestMindMapModels:
    @pytest.mark.django_db
    def test_node_defaults(self, mindmap):
        node = MindMapNode.objects.create(mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace)

        assert node.text == ""
        assert node.position == 0
        assert node.parent is None
        assert node.module is None
        assert list(mindmap.nodes.all()) == [node]

    @pytest.mark.django_db
    def test_link_rejects_self_and_duplicate_pair(self, mindmap):
        a = MindMapNode.objects.create(mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace)
        b = MindMapNode.objects.create(mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace)
        MindMapLink.objects.create(
            mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace, source=a, target=b
        )

        with pytest.raises(IntegrityError):
            with transaction.atomic():
                MindMapLink.objects.create(
                    mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace, source=a, target=b
                )

        with pytest.raises(IntegrityError):
            with transaction.atomic():
                MindMapLink.objects.create(
                    mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace, source=a, target=a
                )

    @pytest.mark.django_db
    def test_module_hard_delete_keeps_the_binding_id(self, mindmap, module):
        node = MindMapNode.objects.create(
            mindmap=mindmap, project=mindmap.project, workspace=mindmap.workspace, module=module
        )

        # DO_NOTHING and no DB constraint: the node keeps the id, serialize_mindmap reports it unavailable.
        module_id = module.id
        module.delete(soft=False)
        node.refresh_from_db()

        assert node.module_id == module_id
