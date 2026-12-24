# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Two work items have at most one relation, through the app API or the public v1 API.

Work items that are already related are skipped: no second, contradicting relation is
saved and the activity does not list a relation that was not added.
"""

import json
import threading
from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from django.db import connection
from rest_framework import status
from rest_framework.throttling import SimpleRateThrottle

from plane.db.models import Issue, IssueRelation, Project, ProjectMember
from plane.utils.issue_relation import create_issue_relations

# (relation asked for, type saved, whether the URL work item is the saved ``issue``)
RELATIONS = [
    ("blocking", "blocked_by", False),
    ("blocked_by", "blocked_by", True),
    ("duplicate", "duplicate", True),
    ("relates_to", "relates_to", True),
    ("start_before", "start_before", True),
    ("start_after", "start_before", False),
    ("finish_before", "finish_before", True),
    ("finish_after", "finish_before", False),
]
RELATION_TYPES = [relation[0] for relation in RELATIONS]


@pytest.fixture(autouse=True)
def local_throttle_cache(monkeypatch):
    """Give every test its own v1 API rate limit."""
    monkeypatch.setattr(SimpleRateThrottle, "cache", LocMemCache(f"throttle-{uuid4().hex}", {}))


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Relations", identifier="REL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def issue(workspace, project):
    return Issue.objects.create(name="Work item", project=project, workspace=workspace)


@pytest.fixture
def other_issue(workspace, project):
    return Issue.objects.create(name="Other work item", project=project, workspace=workspace)


@pytest.fixture
def third_issue(workspace, project):
    return Issue.objects.create(name="Third work item", project=project, workspace=workspace)


@pytest.fixture(params=["app", "v1"])
def api(request, workspace, project):
    """Return ``(post, activity)`` for one of the two endpoints that create relations."""
    base = f"workspaces/{workspace.slug}/projects/{project.id}"
    if request.param == "app":
        client = request.getfixturevalue("session_client")
        url = f"/api/{base}/issues/%s/issue-relation/"
        module = "plane.app.views.issue.relation"
    else:
        client = request.getfixturevalue("api_key_client")
        url = f"/api/v1/{base}/work-items/%s/relations/"
        module = "plane.api.views.issue"

    def post(issue, relation_type, *others):
        payload = {"relation_type": relation_type, "issues": [str(other.id) for other in others]}
        return client.post(url % issue.id, payload, format="json")

    # base_host needs APP_BASE_URL, which is unset in tests
    with (
        mock.patch(f"{module}.issue_activity") as activity,
        mock.patch(f"{module}.base_host", return_value="http://testserver"),
    ):
        yield post, activity


def _saved():
    return set(IssueRelation.objects.values_list("issue_id", "related_issue_id", "relation_type"))


def _logged_issues(activity):
    """Work items that get an entry in the activity, in order."""
    return [
        issue_id
        for call in activity.delay.call_args_list
        for issue_id in json.loads(call.kwargs["requested_data"])["issues"]
    ]


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueRelationPerPair:
    @pytest.mark.parametrize("relation_type, saved_type, is_forward", RELATIONS)
    def test_first_relation_is_saved_and_logged(self, api, issue, other_issue, relation_type, saved_type, is_forward):
        post, activity = api

        response = post(issue, relation_type, other_issue)

        assert response.status_code == status.HTTP_201_CREATED
        assert len(response.data) == 1
        pair = (issue.id, other_issue.id) if is_forward else (other_issue.id, issue.id)
        assert _saved() == {(*pair, saved_type)}
        assert _logged_issues(activity) == [str(other_issue.id)]

    @pytest.mark.parametrize("relation_type", RELATION_TYPES)
    def test_repeating_a_relation_changes_nothing(self, api, issue, other_issue, relation_type):
        post, activity = api
        post(issue, relation_type, other_issue)
        saved = _saved()

        response = post(issue, relation_type, other_issue)

        assert response.status_code == status.HTTP_201_CREATED
        assert _saved() == saved
        assert _logged_issues(activity) == [str(other_issue.id)]

    # each type once as the existing relation and once as the new one, never the same relation seen from the other side
    @pytest.mark.parametrize("existing, relation_type", zip(RELATION_TYPES, RELATION_TYPES[3:] + RELATION_TYPES[:3]))
    @pytest.mark.parametrize("from_other_side", [False, True])
    def test_related_work_items_are_skipped(self, api, issue, other_issue, existing, relation_type, from_other_side):
        post, activity = api
        post(issue, existing, other_issue)
        saved = _saved()

        if from_other_side:
            response = post(other_issue, relation_type, issue)
        else:
            response = post(issue, relation_type, other_issue)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data == []
        assert _saved() == saved
        assert _logged_issues(activity) == [str(other_issue.id)]

    def test_two_work_items_cannot_block_each_other(self, api, issue, other_issue):
        post, _ = api
        post(issue, "blocking", other_issue)

        response = post(other_issue, "blocking", issue)

        assert response.data == []
        assert _saved() == {(other_issue.id, issue.id, "blocked_by")}

    def test_only_unrelated_work_items_are_added(self, api, issue, other_issue, third_issue):
        post, activity = api
        post(issue, "blocking", other_issue)

        response = post(issue, "relates_to", other_issue, third_issue)

        assert response.status_code == status.HTTP_201_CREATED
        assert [str(item["id"]) for item in response.data] == [str(third_issue.id)]
        assert _saved() == {(other_issue.id, issue.id, "blocked_by"), (issue.id, third_issue.id, "relates_to")}
        assert _logged_issues(activity) == [str(other_issue.id), str(third_issue.id)]

    @pytest.mark.usefixtures("mock_celery")
    def test_a_removed_relation_can_be_replaced(self, api, issue, other_issue):
        post, _ = api
        post(issue, "blocking", other_issue)
        IssueRelation.objects.get().delete()

        response = post(issue, "relates_to", other_issue)

        assert response.status_code == status.HTTP_201_CREATED
        assert _saved() == {(issue.id, other_issue.id, "relates_to")}

    def test_relations_across_projects_are_skipped_too(self, api, workspace, create_user, issue):
        post, activity = api
        other_project = Project.objects.create(
            name="Other project", identifier="OTHER", workspace=workspace, created_by=create_user
        )
        ProjectMember.objects.create(project=other_project, member=create_user, workspace=workspace, role=20)
        other_issue = Issue.objects.create(name="Other project item", project=other_project, workspace=workspace)
        post(issue, "blocking", other_issue)

        response = post(issue, "relates_to", other_issue)

        assert response.data == []
        assert _saved() == {(other_issue.id, issue.id, "blocked_by")}
        assert _logged_issues(activity) == [str(other_issue.id)]


@pytest.mark.contract
@pytest.mark.django_db(transaction=True)
def test_simultaneous_requests_keep_one_relation_per_pair(workspace, create_user, project):
    """Uses ``transaction=True`` so every thread sees what the others commit."""
    issue_ids = [
        Issue.objects.create(name=f"Work item {index}", project=project, workspace=workspace).id for index in range(6)
    ]
    errors = []

    def relate(index):
        issue_id = issue_ids[index % len(issue_ids)]
        related_ids = [other_id for other_id in issue_ids if other_id != issue_id]
        if index % 2:
            related_ids.reverse()
        try:
            create_issue_relations(
                issue_id, related_ids, RELATION_TYPES[index % len(RELATION_TYPES)], project, create_user
            )
        except Exception as error:
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=relate, args=(index,)) for index in range(24)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    pairs = [frozenset(pair) for pair in IssueRelation.objects.values_list("issue_id", "related_issue_id")]
    assert errors == []
    assert len(pairs) == len(set(pairs)) == 15
