# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Dedicated module endpoints emit work-item updates for saved associations."""

import pytest

from plane.db.models import Issue, Module, ModuleIssue, Project, ProjectMember, State

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture
def setup(workspace, create_user, mock_celery, settings):
    settings.WEB_URL = "http://localhost:3000"
    project = Project.objects.create(name="Modules", identifier="MW", workspace=workspace)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    state = State.objects.create(name="Todo", group="backlog", project=project)
    issues = [
        Issue.objects.create(name=f"Issue {i}", project=project, workspace=workspace, state=state) for i in range(2)
    ]
    modules = [Module.objects.create(name=f"Module {i}", project=project, workspace=workspace) for i in range(2)]
    mock_celery.reset_mock()
    return project, issues, modules


def events(mock_celery):
    return [
        call.kwargs
        for call in mock_celery.call_args_list
        if call.kwargs.get("event") == "issue" and call.kwargs.get("field") == "modules"
    ]


def link(project, issue, module):
    return ModuleIssue.objects.create(project=project, workspace=project.workspace, issue=issue, module=module)


def assert_event(event, workspace, user, issue, before, after):
    assert event == {
        "event": "issue",
        "verb": "updated",
        "field": "modules",
        "old_value": sorted(str(module.id) for module in before),
        "new_value": sorted(str(module.id) for module in after),
        "actor_id": str(user.id),
        "slug": workspace.slug,
        "current_site": "http://localhost:3000",
        "event_id": str(issue.id),
        "old_identifier": None,
        "new_identifier": None,
    }


def test_app_issue_modules_add_remove_clear_and_noops(setup, session_client, workspace, create_user, mock_celery):
    project, issues, modules = setup
    issue = issues[0]
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/modules/"

    response = session_client.post(url, {"modules": [str(module.id) for module in modules]}, format="json")
    assert response.status_code == 201, response.data
    assert len(events(mock_celery)) == 1
    assert_event(events(mock_celery)[0], workspace, create_user, issue, [], modules)

    mock_celery.reset_mock()
    response = session_client.post(url, {"modules": [str(module.id) for module in reversed(modules)]}, format="json")
    assert response.status_code == 201
    assert events(mock_celery) == []

    for index, remaining in [(0, [modules[1]]), (1, [])]:
        mock_celery.reset_mock()
        previous = modules if index == 0 else [modules[1]]
        response = session_client.post(url, {"removed_modules": [str(modules[index].id)]}, format="json")
        assert response.status_code == 201
        assert len(events(mock_celery)) == 1
        assert_event(events(mock_celery)[0], workspace, create_user, issue, previous, remaining)

    mock_celery.reset_mock()
    response = session_client.post(url, {"removed_modules": [str(modules[1].id)]}, format="json")
    assert response.status_code == 201
    assert events(mock_celery) == []


@pytest.mark.parametrize("public", [False, True])
def test_bulk_add_only_notifies_changed_issues(
    public, setup, session_client, api_key_client, workspace, create_user, mock_celery
):
    project, issues, modules = setup
    module = modules[0]
    link(project, issues[0], module)
    prefix, route = ("/api/v1", "module-issues") if public else ("/api", "issues")
    client = api_key_client if public else session_client
    url = f"{prefix}/workspaces/{workspace.slug}/projects/{project.id}/modules/{module.id}/{route}/"
    response = client.post(url, {"issues": [str(issue.id) for issue in issues]}, format="json")
    assert response.status_code == (200 if public else 201), response.data
    assert ModuleIssue.objects.filter(module=module).count() == 2
    assert len(events(mock_celery)) == 1
    assert_event(events(mock_celery)[0], workspace, create_user, issues[1], [], [module])


@pytest.mark.parametrize("public", [False, True])
def test_delete_preserves_other_modules_and_does_not_repeat(
    public, setup, session_client, api_key_client, workspace, create_user, mock_celery
):
    project, issues, modules = setup
    issue = issues[0]
    for module in modules:
        link(project, issue, module)
    prefix, route = ("/api/v1", "module-issues") if public else ("/api", "issues")
    client = api_key_client if public else session_client
    url = f"{prefix}/workspaces/{workspace.slug}/projects/{project.id}/modules/{modules[0].id}/{route}/{issue.id}/"
    response = client.delete(url)
    assert response.status_code == 204, response.data
    assert len(events(mock_celery)) == 1
    assert_event(events(mock_celery)[0], workspace, create_user, issue, modules, [modules[1]])
    assert ModuleIssue.objects.filter(issue=issue, module=modules[1]).exists()

    mock_celery.reset_mock()
    response = client.delete(url)
    assert response.status_code == (404 if public else 204)
    assert events(mock_celery) == []


def test_foreign_module_is_ignored_without_webhook(setup, session_client, workspace, mock_celery):
    project, issues, _ = setup
    other_project = Project.objects.create(name="Other", identifier="OTHER", workspace=workspace)
    foreign_module = Module.objects.create(name="Foreign", project=other_project, workspace=workspace)
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issues[0].id}/modules/"
    response = session_client.post(url, {"modules": [str(foreign_module.id)]}, format="json")
    assert response.status_code == 201, response.data
    assert not ModuleIssue.objects.filter(issue=issues[0]).exists()
    assert events(mock_celery) == []


def test_add_and_remove_same_module_has_no_net_change(setup, session_client, workspace, mock_celery):
    project, issues, modules = setup
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issues[0].id}/modules/"
    response = session_client.post(
        url, {"modules": [str(modules[0].id)], "removed_modules": [str(modules[0].id)]}, format="json"
    )
    assert response.status_code == 201, response.data
    assert not ModuleIssue.objects.filter(issue=issues[0]).exists()
    assert events(mock_celery) == []


@pytest.mark.parametrize("public", [False, True])
def test_bulk_add_emits_one_update_for_each_saved_issue(
    public, setup, session_client, api_key_client, workspace, create_user, mock_celery
):
    project, issues, modules = setup
    prefix, route = ("/api/v1", "module-issues") if public else ("/api", "issues")
    client = api_key_client if public else session_client
    url = f"{prefix}/workspaces/{workspace.slug}/projects/{project.id}/modules/{modules[0].id}/{route}/"
    response = client.post(url, {"issues": [str(issue.id) for issue in issues]}, format="json")
    assert response.status_code == (200 if public else 201), response.data
    queued = {event["event_id"]: event for event in events(mock_celery)}
    assert len(queued) == len(issues)
    for issue in issues:
        assert_event(queued[str(issue.id)], workspace, create_user, issue, [], [modules[0]])
