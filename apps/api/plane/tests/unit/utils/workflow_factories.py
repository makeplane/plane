# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Small builders shared by the workflow engine tests."""

from uuid import uuid4

from django.utils import timezone

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueRelation,
    Project,
    ProjectMember,
    State,
    User,
    WorkflowRule,
    WorkspaceMember,
)


def tag() -> str:
    return uuid4().hex[:8]


def make_user(workspace, project=None, role=15, **fields):
    user = User.objects.create(email=f"{tag()}@projia.test", username=tag(), **fields)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, workspace=workspace, member=user, role=role)
    return user


def make_project(workspace, owner, **fields):
    name = tag()
    project = Project.objects.create(
        name=name, identifier=name[:5].upper(), workspace=workspace, created_by=owner, **fields
    )
    for sequence, group in enumerate(("backlog", "unstarted", "started", "completed", "cancelled")):
        State.objects.create(
            name=group.title(),
            group=group,
            color="#000000",
            project=project,
            workspace=workspace,
            sequence=(sequence + 1) * 1000,
            default=group == "backlog",
        )
    return project


def state_of(project, group):
    return State.objects.get(project=project, group=group)


def make_issue(project, group="started", assignees=(), **fields):
    issue = Issue.objects.create(
        project=project,
        workspace=project.workspace,
        name=tag(),
        state=state_of(project, group),
        **fields,
    )
    for user in assignees:
        IssueAssignee.objects.create(issue=issue, assignee=user, project=project, workspace=project.workspace)
    return issue


def relate(issue, other, relation_type="duplicate"):
    return IssueRelation.objects.create(
        issue=issue,
        related_issue=other,
        relation_type=relation_type,
        project=issue.project,
        workspace=issue.workspace,
    )


def make_rule(trigger, trigger_config, actions, conditions=(), **fields):
    fields.setdefault("name", tag())
    fields.setdefault("is_enabled", True)
    fields.setdefault("enabled_at", timezone.now())
    return WorkflowRule.objects.create(
        trigger=trigger,
        trigger_config=trigger_config,
        conditions=list(conditions),
        actions=list(actions),
        **fields,
    )


def notify(*recipients, channels=("in_app",)):
    return {"type": "notify", "config": {"recipients": list(recipients), "channels": list(channels)}}
