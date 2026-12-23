# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""issue_export_task: guests only export issues they created unless guest_view_all_features."""

import json
import zipfile
from unittest.mock import patch
from uuid import uuid4

import pytest

from plane.bgtasks.export_task import issue_export_task
from plane.db.models import ExporterHistory, Issue, IssueRelation, Project, ProjectMember, User, WorkspaceMember

pytestmark = pytest.mark.unit


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Export", identifier="EXP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def make_member(db, workspace, project):
    def make(project_role):
        unique_id = uuid4().hex[:8]
        user = User.objects.create(email=f"user-{unique_id}@plane.so", username=f"user_{unique_id}")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=project_role)
        return user

    return make


def _make_issue(name, project, author):
    issue = Issue(name=name, project=project, workspace=project.workspace)
    issue.save(created_by_id=author.id)
    return issue


def _exported_rows(workspace, project, user):
    exporter = ExporterHistory.objects.create(
        workspace=workspace, project=[project.id], initiated_by=user, provider="json", type="issue_exports"
    )
    with patch("plane.bgtasks.export_task.upload_to_s3") as upload:
        issue_export_task(
            provider="json",
            workspace_id=workspace.id,
            project_ids=[str(project.id)],
            token_id=exporter.token,
            multiple=False,
            slug=workspace.slug,
        )
    assert upload.called, ExporterHistory.objects.get(pk=exporter.pk).reason
    with zipfile.ZipFile(upload.call_args.args[0]) as zf:
        return [row for f in zf.namelist() for row in json.loads(zf.read(f))]


def _exported_names(workspace, project, user):
    return {row["name"] for row in _exported_rows(workspace, project, user)}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "project_role, guest_view_all_features, expected",
    [
        (5, False, {"own"}),
        (5, True, {"own", "other"}),
        (15, False, {"own", "other"}),
    ],
)
def test_export_respects_guest_scope(
    workspace, project, create_user, make_member, project_role, guest_view_all_features, expected
):
    Project.objects.filter(pk=project.pk).update(guest_view_all_features=guest_view_all_features)
    user = make_member(project_role)
    _make_issue("own", project, user)
    _make_issue("other", project, create_user)

    assert _exported_names(workspace, project, user) == expected


@pytest.mark.django_db
@pytest.mark.parametrize("in_secret_project, expected", [(False, {"EXP-1"}), (True, {"EXP-1", "SEC-1"})])
def test_export_relations_only_list_visible_work_items(
    workspace, project, create_user, make_member, in_secret_project, expected
):
    user = make_member(15)
    secret = Project.objects.create(
        name="Secret", identifier="SEC", workspace=workspace, created_by=create_user, network=0
    )
    ProjectMember.objects.create(project=secret, member=create_user, workspace=workspace, role=20)
    if in_secret_project:
        ProjectMember.objects.create(project=secret, member=user, workspace=workspace, role=15)
    visible = _make_issue("visible", project, create_user)
    hidden = _make_issue("hidden", secret, create_user)
    exported = _make_issue("exported", project, create_user)
    IssueRelation.objects.create(
        issue=exported, related_issue=visible, relation_type="relates_to", project=project, workspace=workspace
    )
    IssueRelation.objects.create(
        issue=hidden, related_issue=exported, relation_type="blocked_by", project=project, workspace=workspace
    )

    rows = _exported_rows(workspace, project, user)
    (row,) = [row for row in rows if row["name"] == "exported"]
    assert {relation["issue"] for relation in row["relations"]} == expected
