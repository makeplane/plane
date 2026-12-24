# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Triggers on tracked tables write the domain_events outbox."""

import json

import pytest
from django.db import connection, transaction
from django.utils import timezone

from plane.db.models import DomainEvent, FileAsset, Issue
from plane.events import registry, sql
from plane.tests.unit.utils.workflow_factories import make_issue, make_project

pytestmark = pytest.mark.unit


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user)


def events_for(entity_id):
    return DomainEvent.objects.filter(entity_id=entity_id).order_by("id")


@pytest.mark.django_db
def test_create_emits_one_event(project):
    issue = make_issue(project)

    events = list(events_for(issue.id))
    assert len(events) == 1
    event = events[0]
    assert event.type == "work_item.created"
    assert event.entity_type == "work_item"
    assert event.workspace_id == project.workspace_id
    assert event.project_id == project.id
    assert event.previous == {}
    assert event.current["name"] == issue.name
    assert event.current["state_id"] == str(issue.state_id)
    assert event.current["priority"] == "none"
    assert "name" in event.changed_fields
    assert "description_html" not in event.current
    assert event.actor_type == "SYSTEM"
    assert event.actor_id is None
    assert event.origin == "system"
    assert event.chain_depth == 0
    assert event.schema_version == 1
    assert event.event_id is not None
    assert event.occurred_at is not None
    assert event.published_at is None


@pytest.mark.django_db
def test_update_records_old_and_new(project):
    issue = make_issue(project)

    issue.priority = "high"
    issue.save()

    events = list(events_for(issue.id))
    assert len(events) == 2
    event = events[-1]
    assert event.type == "work_item.updated"
    assert event.previous == {"priority": "none"}
    assert event.current == {"priority": "high"}
    assert event.changed_fields == ["priority"]


@pytest.mark.django_db
def test_noop_save_emits_nothing(project):
    issue = make_issue(project)
    before = events_for(issue.id).count()

    issue.save()

    assert events_for(issue.id).count() == before


@pytest.mark.django_db
def test_description_change_is_flag_only(project):
    issue = make_issue(project)
    secret = "very long description that must never be copied into an event"

    issue.description_html = f"<p>{secret}</p>"
    issue.save()

    event = events_for(issue.id).order_by("-id").first()
    assert event.type == "work_item.updated"
    assert event.changed_fields == ["description_html"]
    assert event.previous == {}
    assert event.current == {}
    payload = json.dumps([event.previous, event.current, event.changed_fields])
    assert secret not in payload


@pytest.mark.django_db
def test_queryset_update_emits(project):
    issue = make_issue(project)

    Issue.objects.filter(pk=issue.id).update(priority="urgent")

    event = events_for(issue.id).order_by("-id").first()
    assert event.type == "work_item.updated"
    assert event.previous == {"priority": "none"}
    assert event.current == {"priority": "urgent"}
    assert event.changed_fields == ["priority"]


@pytest.mark.django_db
def test_bulk_create_emits(project):
    issues = Issue.objects.bulk_create(
        [Issue(project=project, workspace=project.workspace, name=f"bulk-{n}") for n in range(2)]
    )

    for issue in issues:
        events = list(events_for(issue.id))
        assert len(events) == 1
        assert events[0].type == "work_item.created"


@pytest.mark.django_db
def test_bulk_update_emits(project):
    issues = list(
        Issue.objects.bulk_create(
            [Issue(project=project, workspace=project.workspace, name=f"bulk-update-{n}") for n in range(2)]
        )
    )
    for issue in issues:
        issue.priority = "high"
    Issue.objects.bulk_update(issues, ["priority"])

    for issue in issues:
        event = events_for(issue.id).order_by("-id").first()
        assert event.type == "work_item.updated"
        assert event.previous == {"priority": "none"}
        assert event.current == {"priority": "high"}
        assert event.changed_fields == ["priority"]


@pytest.mark.django_db
def test_soft_delete_and_restore(project):
    issue = make_issue(project)

    issue.deleted_at = timezone.now()
    issue.save()

    event = events_for(issue.id).order_by("-id").first()
    assert event.type == "work_item.deleted"
    assert event.previous["name"] == issue.name
    assert event.current == {}

    restored = Issue.all_objects.get(pk=issue.id)
    restored.deleted_at = None
    restored.save()

    event = events_for(issue.id).order_by("-id").first()
    assert event.type == "work_item.restored"
    assert event.previous == {}
    assert event.current["name"] == issue.name


@pytest.mark.django_db
def test_hard_delete_after_soft_delete_is_silent(project):
    issue = make_issue(project)
    issue_id = issue.id
    issue.deleted_at = timezone.now()
    issue.save()
    before = events_for(issue_id).count()

    issue.delete(soft=False)

    assert events_for(issue_id).count() == before


@pytest.mark.django_db
def test_rollback_leaves_no_event(project):
    issue = Issue(project=project, workspace=project.workspace, name="rolled back")
    issue_id = issue.id
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            issue.save()
            raise RuntimeError("roll back")

    assert not DomainEvent.objects.filter(entity_id=issue_id).exists()
    assert not Issue.all_objects.filter(pk=issue_id).exists()


@pytest.mark.django_db
def test_every_table_spec_matches_the_schema():
    with connection.cursor() as cursor:
        for spec in registry.TABLES:
            description = connection.introspection.get_table_description(cursor, spec.table)
            columns = {column.name for column in description}
            required = set(spec.tracked) | set(spec.masked) | {"id", "workspace_id", "deleted_at"}
            if spec.project_column:
                required.add(spec.project_column)
            missing = required - columns
            assert not missing, f"{spec.table} is missing {sorted(missing)}"
            assert spec.entity, spec.table


@pytest.mark.django_db
def test_drop_stops_events(project):
    issue = make_issue(project)
    before = events_for(issue.id).count()

    sql.drop(connection)
    try:
        issue.priority = "high"
        issue.save()
        assert events_for(issue.id).count() == before
    finally:
        sql.install(connection)


@pytest.mark.django_db
def test_attachment_filter_ignores_other_files(project):
    issue = make_issue(project)
    common = {"asset": "a.png", "workspace": project.workspace, "project": project, "issue": issue}

    other = FileAsset.objects.create(entity_type="ISSUE_DESCRIPTION", **common)
    attachment = FileAsset.objects.create(entity_type="ISSUE_ATTACHMENT", **common)

    assert not events_for(other.id).exists()
    assert [event.type for event in events_for(attachment.id)] == ["attachment.created"]


@pytest.mark.django_db
def test_disabled_setting_removes_the_triggers(project, settings):
    settings.DOMAIN_EVENTS_ENABLED = False
    sql.sync(connection)

    issue = make_issue(project)

    assert not events_for(issue.id).exists()


@pytest.mark.django_db
def test_writes_work_when_the_event_table_is_absent(project):
    # a database migrated back past 0164 must not keep triggers that write to the missing table
    with connection.cursor() as cursor:
        cursor.execute("ALTER TABLE domain_events RENAME TO domain_events_gone")
    sql.sync(connection)

    make_issue(project)

    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM domain_events_gone")
        cursor.execute("ALTER TABLE domain_events_gone RENAME TO domain_events")


@pytest.mark.django_db
def test_table_missing_a_column_is_left_without_a_trigger(project, monkeypatch):
    broken = registry.TableSpec(table="issues", entity="work_item", tracked=("name", "not_yet_migrated"))
    monkeypatch.setattr(sql, "TABLES", (broken,))
    sql.sync(connection)

    issue = make_issue(project)

    assert not events_for(issue.id).exists()
