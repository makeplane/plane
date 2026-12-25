# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The event hub's own queries, run against the real outbox table."""

import re
from pathlib import Path

import pytest
from django.db import connection

from plane.db.models import DomainEvent, Issue
from plane.tests.unit.utils.workflow_factories import make_issue, make_project, state_of

# mounted by docker-compose-test.yml
HUB_SQL = Path("/hub/sql")

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(not HUB_SQL.is_dir(), reason="the hub's source is not mounted"),
]


def run(name, **params):
    sql = (HUB_SQL / name).read_text(encoding="utf-8").replace("%", "%%")
    with connection.cursor() as cursor:
        cursor.execute(re.sub(r"\$(\d+)", r"%(p\1)s", sql), params)
        return cursor.fetchall() if cursor.description else []


@pytest.mark.django_db
def test_hub_queries_fit_the_outbox(workspace, create_user):
    project = make_project(workspace, create_user)
    issue = make_issue(project, "started")
    Issue.objects.filter(pk=issue.pk).update(state=state_of(project, "completed"))
    change = DomainEvent.objects.get(entity_id=issue.pk, type="work_item.updated")

    rows = run("pending.sql", p1=list(range(16)), p2=16)
    wanted = [str(event_id) for _, event_id, is_wanted in rows if is_wanted]

    assert len(rows) == DomainEvent.objects.count()
    assert wanted == [str(change.event_id)]
    assert run("lag.sql")[0][0] >= 0
    run("mark.sql", p1=[row[0] for row in rows])
    assert run("pending.sql", p1=list(range(16)), p2=16) == []
