# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""`!` and `#` in a comment search the whole workspace, behind a plan flag."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import CHAT_FLAG_CODE, EDITOR_REFERENCES_FLAG_CODE
from plane.db.models import Issue, Label, Module, Project, ProjectMember
from plane.utils.content_validator import validate_html_content


@pytest.fixture
def make_project(db, workspace, create_user):
    def make(identifier, role=20):
        project = Project.objects.create(
            name=identifier, identifier=identifier, workspace=workspace, created_by=create_user
        )
        if role:
            ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=role)
        Issue.objects.create(name=f"login page {identifier}", project=project)
        Module.objects.create(name=f"login module {identifier}", project=project, workspace=workspace)
        Label.objects.create(name=f"login-{identifier}", project=project, workspace=workspace)
        return project

    return make


def _get(client, workspace, **params):
    return client.get(f"/api/workspaces/{workspace.slug}/editor-references/", params)


def _identifiers(rows):
    return [row["project__identifier"] for row in rows]


@pytest.mark.contract
@pytest.mark.django_db
def test_every_project_of_the_user_is_searched_with_the_current_one_first(session_client, workspace, make_project):
    current = make_project("AAA")
    make_project("BBB")
    make_project("OUT", role=None)

    items = _get(session_client, workspace, type="item", query="login", project_id=str(current.id))
    labels = _get(session_client, workspace, type="label", query="login", project_id=str(current.id))

    assert items.status_code == status.HTTP_200_OK, items.data
    assert _identifiers(items.data["work_items"]) == ["AAA", "BBB"]
    assert _identifiers(items.data["modules"]) == ["AAA", "BBB"]
    assert _identifiers(labels.data["labels"]) == ["AAA", "BBB"]


@pytest.mark.contract
@pytest.mark.django_db
def test_a_work_item_is_found_by_its_identifier(session_client, workspace, make_project):
    make_project("AAA")
    make_project("BBB")

    response = _get(session_client, workspace, type="item", query="bbb-1")

    assert _identifiers(response.data["work_items"]) == ["BBB"]


@pytest.mark.contract
@pytest.mark.django_db
def test_a_guest_does_not_find_work_items_of_others(session_client, workspace, teammate_project):
    response = _get(session_client, workspace, type="item", query="secret")

    assert response.data["work_items"] == []


@pytest.fixture
def teammate_project(db, workspace, create_user):
    project = Project.objects.create(name="GST", identifier="GST", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=5)
    issue = Issue.objects.create(name="secret", project=project)
    Issue.objects.filter(pk=issue.pk).update(created_by=None)
    return project


@pytest.mark.contract
@pytest.mark.django_db
def test_nothing_is_searched_when_the_feature_is_off(session_client, workspace, make_project):
    make_project("AAA")
    FeatureFlag.objects.update_or_create(
        code=EDITOR_REFERENCES_FLAG_CODE,
        defaults={"name": "references", "limit_type": "boolean", "is_active": True},
    )

    for kind in ("item", "label"):
        response = _get(session_client, workspace, type=kind, query="login")
        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data


@pytest.mark.unit
def test_inserted_links_survive_sanitising():
    html = (
        '<p><a target="_blank" href="/acme/browse/AAA-1/">AAA-1 login</a> '
        '<a href="/acme/projects/p/modules/m/">module</a> '
        '<a href="/acme/projects/p/issues/?label=l">#bug</a></p>'
    )

    is_valid, error, clean = validate_html_content(html)

    assert is_valid, error
    for href in ("/acme/browse/AAA-1/", "/acme/projects/p/modules/m/", "/acme/projects/p/issues/?label=l"):
        assert f'href="{href}"' in clean


def _switch_off(code):
    FeatureFlag.objects.filter(code=code).delete()
    FeatureFlag.objects.create(code=code, name=code, is_active=True)


@pytest.mark.contract
@pytest.mark.django_db
def test_chat_context_works_without_the_editor_references_flag(session_client, workspace, make_project):
    make_project("AAA")
    _switch_off(EDITOR_REFERENCES_FLAG_CODE)

    response = _get(session_client, workspace, type="item", query="login", context="chat")

    assert response.status_code == status.HTTP_200_OK, response.data
    assert _identifiers(response.data["work_items"]) == ["AAA"]


@pytest.mark.contract
@pytest.mark.django_db
def test_chat_context_is_refused_without_the_chat_flag(session_client, workspace):
    _switch_off(CHAT_FLAG_CODE)

    response = _get(session_client, workspace, type="item", query="login", context="chat")

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
def test_project_only_leaves_other_projects_out(session_client, workspace, make_project):
    current = make_project("AAA")
    make_project("BBB")

    response = _get(
        session_client, workspace, type="item", query="login", project_id=str(current.id), project_only="true"
    )

    assert _identifiers(response.data["work_items"]) == ["AAA"]
    assert _identifiers(response.data["modules"]) == ["AAA"]
