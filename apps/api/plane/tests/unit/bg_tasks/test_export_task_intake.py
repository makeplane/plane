# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""issue_export_task leaves out Intake requests that are not accepted.

Intake requests are work items in the project's triage state until they are
accepted. The export read ``Issue.objects``, which keeps triage items, so
pending and declined requests were exported as work items.
"""

import json
import zipfile
from unittest.mock import patch

import pytest

from plane.bgtasks.export_task import issue_export_task
from plane.db.models import ExporterHistory, Intake, IntakeIssue, Issue, Project, ProjectMember, State

pytestmark = pytest.mark.unit


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Export", identifier="EXP", workspace=workspace, created_by=create_user, intake_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def _exported_names(workspace, project, user):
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
        return sorted(row["name"] for f in zf.namelist() for row in json.loads(zf.read(f)))


@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
def test_export_leaves_out_intake_requests_not_accepted(workspace, project, create_user):
    todo = State.objects.create(name="Todo", group="unstarted", project=project, workspace=workspace, default=True)
    triage = State.objects.create(name="Triage", group="triage", project=project, workspace=workspace)
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)

    Issue.objects.create(name="work item", project=project, workspace=workspace, state=todo)
    intake_requests = [
        ("pending", -2, triage),
        ("declined", -1, triage),
        ("snoozed", 0, triage),
        ("duplicate", 2, triage),
        ("accepted", 1, todo),
    ]
    for name, intake_status, state in intake_requests:
        issue = Issue.objects.create(name=name, project=project, workspace=workspace, state=state)
        IntakeIssue.objects.create(
            intake=intake, issue=issue, status=intake_status, project=project, workspace=workspace
        )

    assert _exported_names(workspace, project, create_user) == ["accepted", "work item"]
