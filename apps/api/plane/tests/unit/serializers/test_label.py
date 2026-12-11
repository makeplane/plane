# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone
from plane.app.serializers import LabelSerializer
from plane.db.models import Project, Label


@pytest.mark.unit
class TestLabelSerializer:
    """Test the LabelSerializer"""

    @pytest.mark.django_db
    def test_label_serializer_create_valid_data(self, db, workspace):
        """Test creating a label with valid data"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)

        serializer = LabelSerializer(
            data={"name": "Test Label"},
            context={"project_id": project.id},
        )
        assert serializer.is_valid()
        assert serializer.errors == {}
        serializer.save(project_id=project.id)

        label = Label.objects.all().first()
        assert label.name == "Test Label"
        assert label.project == project
        assert label

    @pytest.mark.django_db
    def test_label_serializer_create_duplicate_name(self, db, workspace):
        """Test creating a label with a duplicate name"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)

        Label.objects.create(name="Test Label", project=project)

        serializer = LabelSerializer(data={"name": "Test Label"}, context={"project_id": project.id})
        assert not serializer.is_valid()
        assert serializer.errors == {"name": ["LABEL_NAME_ALREADY_EXISTS"]}

    @pytest.mark.django_db
    def test_label_serializer_rejects_self_as_parent(self, db, workspace):
        """A label cannot be set as its own parent"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)
        label = Label.objects.create(name="Bug", project=project)

        serializer = LabelSerializer(
            instance=label,
            data={"parent": label.id},
            context={"project_id": project.id},
            partial=True,
        )
        assert not serializer.is_valid()
        assert serializer.errors == {"parent": ["LABEL_PARENT_CREATES_CYCLE"]}

    @pytest.mark.django_db
    def test_label_serializer_rejects_descendant_as_parent(self, db, workspace):
        """A label cannot be moved under one of its own children or grandchildren"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)
        grandparent = Label.objects.create(name="Area", project=project)
        parent = Label.objects.create(name="Frontend", project=project, parent=grandparent)
        child = Label.objects.create(name="Forms", project=project, parent=parent)

        for descendant in (parent, child):
            serializer = LabelSerializer(
                instance=grandparent,
                data={"parent": descendant.id},
                context={"project_id": project.id},
                partial=True,
            )
            assert not serializer.is_valid()
            assert serializer.errors == {"parent": ["LABEL_PARENT_CREATES_CYCLE"]}

        grandparent.refresh_from_db()
        assert grandparent.parent is None

    @pytest.mark.django_db
    def test_label_serializer_rejects_cycle_through_soft_deleted_label(self, db, workspace):
        """A soft-deleted label in the middle of the chain still counts as an ancestor"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)
        top = Label.objects.create(name="Area", project=project)
        middle = Label.objects.create(name="Frontend", project=project, parent=top)
        bottom = Label.objects.create(name="Forms", project=project, parent=middle)
        Label.all_objects.filter(pk=middle.pk).update(deleted_at=timezone.now())

        serializer = LabelSerializer(
            instance=top,
            data={"parent": bottom.id},
            context={"project_id": project.id},
            partial=True,
        )
        assert not serializer.is_valid()
        assert serializer.errors == {"parent": ["LABEL_PARENT_CREATES_CYCLE"]}

    @pytest.mark.django_db
    def test_label_serializer_allows_valid_parent_change(self, db, workspace):
        """Moving a label under an unrelated label, or clearing its parent, still works"""
        project = Project.objects.create(name="Test Project", identifier="TEST", workspace=workspace)
        area = Label.objects.create(name="Area", project=project)
        other = Label.objects.create(name="Other", project=project)
        child = Label.objects.create(name="Forms", project=project, parent=area)

        serializer = LabelSerializer(
            instance=child,
            data={"parent": other.id},
            context={"project_id": project.id},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        serializer.save()
        child.refresh_from_db()
        assert child.parent == other

        serializer = LabelSerializer(
            instance=child,
            data={"parent": None},
            context={"project_id": project.id},
            partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        serializer.save()
        child.refresh_from_db()
        assert child.parent is None
