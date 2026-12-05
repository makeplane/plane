# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json

import pytest
from django.utils import timezone

from plane.db.models import Issue, IssueRelation, Project, ProjectMember, State, StateGroup
from plane.db.models.project import ProjectNetwork

pytestmark = pytest.mark.contract


@pytest.fixture
def projects(workspace, create_user):
    target = Project.objects.create(workspace=workspace, name="App", identifier="APP")
    library = Project.objects.create(
        workspace=workspace, name="Library", identifier="LIB", network=ProjectNetwork.SECRET.value
    )
    ProjectMember.objects.create(project=target, workspace=workspace, member=create_user, role=20)
    ProjectMember.objects.create(project=library, workspace=workspace, member=create_user, role=15)
    return target, library


def make_state(project, group):
    return State.objects.create(project=project, name=group, group=group, color="#888888")


def link(item, blocker, kind="blocked_by"):
    return IssueRelation.objects.create(project=item.project, issue=item, related_issue=blocker, relation_type=kind)


def filtered_ids(client, project, expression, items):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/list/"
    response = client.get(url, {"issues": ",".join(str(i.pk) for i in items), "filters": json.dumps(expression)})
    assert response.status_code == 200, response.data
    return [str(i["id"]) for i in response.data]


def test_saved_ready_view_tracks_reopened_dependencies(session_client, projects):
    project, library = projects
    todo = make_state(project, StateGroup.UNSTARTED)
    ready, waiting = [Issue.objects.create(project=project, state=todo, name=name) for name in ("Ready", "Waiting")]
    started, done, cancelled = [
        make_state(library, g) for g in (StateGroup.STARTED, StateGroup.COMPLETED, StateGroup.CANCELLED)
    ]
    first = Issue.objects.create(project=library, state=started, name="First dependency")
    second = Issue.objects.create(project=library, state=cancelled, name="Second dependency")
    link(waiting, first)
    link(waiting, second)
    link(first, ready)  # Blocking another item does not prevent starting this one.

    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.pk}/views/"
    expression = {"and": [{"state_group__in": "unstarted"}, {"has_unresolved_blockers__exact": "false"}]}
    created = session_client.post(url, {"name": "Ready to start", "rich_filters": expression}, format="json")
    assert created.status_code == 201, created.data
    view = session_client.get(f"{url}{created.data['id']}/")
    assert view.status_code == 200
    saved = view.data["rich_filters"]
    assert saved == expression

    items = [ready, waiting, first, second]
    assert filtered_ids(session_client, project, saved, items) == [str(ready.pk)]
    assert filtered_ids(session_client, project, {"has_unresolved_blockers__exact": "true"}, items) == [str(waiting.pk)]
    first.state = done
    first.save()
    assert sorted(filtered_ids(session_client, project, saved, items)) == sorted([str(ready.pk), str(waiting.pk)])
    first.state = started
    first.save()
    assert filtered_ids(session_client, project, saved, items) == [str(ready.pk)]


def test_inactive_blockers_and_unrelated_links(session_client, projects):
    project, library = projects
    item = Issue.objects.create(project=project, name="App item", state=make_state(project, StateGroup.UNSTARTED))
    started = make_state(library, StateGroup.STARTED)
    archived = Issue.objects.create(project=library, state=started, name="Archived", archived_at=timezone.now().date())
    deleted = Issue.objects.create(project=library, state=started, name="Removed", deleted_at=timezone.now())
    removed_link = Issue.objects.create(project=library, state=started, name="Former blocker")
    unrelated = Issue.objects.create(project=library, state=started, name="Related")
    link(item, archived)
    link(item, deleted)
    relation = link(item, removed_link)
    IssueRelation.objects.filter(pk=relation.pk).delete()
    link(item, unrelated, "relates_to")

    assert filtered_ids(session_client, project, {"has_unresolved_blockers__exact": "false"}, [item]) == [str(item.pk)]


def test_filter_respects_guest_visibility(session_client, projects, create_user):
    project, library = projects
    ProjectMember.objects.filter(project=project, member=create_user).update(role=5)
    todo = make_state(project, StateGroup.UNSTARTED)
    guest_item = Issue(project=project, state=todo, name="Guest's item")
    guest_item.save(created_by_id=create_user.pk)
    hidden = Issue.objects.create(project=project, state=todo, name="Other member's item")
    blocker = Issue.objects.create(project=library, state=make_state(library, StateGroup.STARTED), name="Library item")
    link(guest_item, blocker)
    link(hidden, blocker)
    items = [guest_item, hidden, blocker]
    assert filtered_ids(session_client, project, {"has_unresolved_blockers__exact": "true"}, items) == [
        str(guest_item.pk)
    ]


@pytest.mark.parametrize("membership", ["absent", "inactive", "removed", "restricted_guest"])
def test_filter_ignores_blocker_outside_viewer_access(session_client, projects, create_user, membership):
    project, library = projects
    member = ProjectMember.objects.filter(project=library, member=create_user)
    if membership == "absent":
        member.delete(soft=False)
    elif membership == "inactive":
        member.update(is_active=False)
    elif membership == "removed":
        member.delete()
    else:
        member.update(role=5)
    item = Issue.objects.create(project=project, name="App item", state=make_state(project, StateGroup.UNSTARTED))
    blocker = Issue.objects.create(project=library, name="Dependency", state=make_state(library, StateGroup.STARTED))
    link(item, blocker)
    ready = {"has_unresolved_blockers__exact": "false"}
    assert filtered_ids(session_client, project, ready, [item]) == [str(item.pk)]
    blocker.state = make_state(library, StateGroup.COMPLETED)
    blocker.save()
    assert filtered_ids(session_client, project, ready, [item]) == [str(item.pk)]


def test_filter_ignores_blocker_immediately_after_project_deletion(session_client, projects):
    project, library = projects
    item = Issue.objects.create(project=project, name="App item", state=make_state(project, StateGroup.UNSTARTED))
    blocker = Issue.objects.create(project=library, name="Dependency", state=make_state(library, StateGroup.STARTED))
    link(item, blocker)
    ready = {"has_unresolved_blockers__exact": "false"}
    assert filtered_ids(session_client, project, ready, [item]) == []
    Project.objects.filter(pk=library.pk).update(deleted_at=timezone.now())
    assert filtered_ids(session_client, project, ready, [item]) == [str(item.pk)]


def test_guest_can_count_their_own_sibling_project_blocker(session_client, projects, create_user):
    project, library = projects
    ProjectMember.objects.filter(project=library, member=create_user).update(role=5)
    item = Issue.objects.create(project=project, name="App item", state=make_state(project, StateGroup.UNSTARTED))
    blocker = Issue(project=library, name="Guest dependency", state=make_state(library, StateGroup.STARTED))
    blocker.save(created_by_id=create_user.pk)
    link(item, blocker)

    assert filtered_ids(session_client, project, {"has_unresolved_blockers__exact": "true"}, [item]) == [str(item.pk)]
