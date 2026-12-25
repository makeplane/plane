# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The hub's worker SQL (apps/ai-hub/sql/worker) against the real tables."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.db import connection
from django.utils import timezone

from plane.ai.workers import PROTOCOL, add_worker, status_of
from plane.db.models import AIJob, AIProvider, AIWorker

SQL = Path("/hub/sql/worker")
pytestmark = [pytest.mark.django_db, pytest.mark.skipif(not SQL.is_dir(), reason="apps/ai-hub is not mounted")]


def run(name, *args):
    """The hub's $1 placeholders, filled the way Django wants them."""
    text = "\n".join(line for line in (SQL / f"{name}.sql").read_text().splitlines() if not line.startswith("--"))
    order = [int(number) for number in re.findall(r"\$(\d+)", text)]
    with connection.cursor() as cursor:
        cursor.execute(re.sub(r"\$\d+", "%s", text), [args[number - 1] for number in order])
        return cursor.fetchall() if cursor.description else cursor.rowcount


def test_a_server_added_in_the_panel_joins_takes_a_job_and_reports():
    worker, token = add_worker("server")
    credential = run("new_credential")[0][0]

    assert run("join", token, credential, "1.0", PROTOCOL) == [(str(worker.pk),)]
    assert run("join", token, credential, "1.0", PROTOCOL) == []
    assert run("authenticate", credential, "1.0", PROTOCOL) == [(str(worker.pk),)]
    assert run("heartbeat", str(worker.pk)) == [("active",)]
    worker.refresh_from_db()
    assert status_of(worker) == "online"

    job = AIJob.objects.create(kind="ping")
    assert run("claim", str(worker.pk)) == [(str(job.pk), "ping", "{}", "", "")]
    assert run("finish", str(job.pk), str(worker.pk), "done", '{"pong": true}', "") == 1
    job.refresh_from_db()
    assert (job.state, job.output, job.attempts) == ("done", {"pong": True}, 1)


def test_the_built_in_worker_is_created_by_the_hub():
    run("join_builtin", "credential", "1.0", PROTOCOL)

    worker = AIWorker.objects.get()
    assert (worker.builtin, worker.state, worker.slots) == (True, "active", 4)


def test_jobs_of_a_lost_worker_are_queued_again_then_failed():
    worker = AIWorker.objects.create(name="w", state="active", last_seen_at=timezone.now() - timedelta(minutes=1))
    first = AIJob.objects.create(kind="ping", state="running", worker=worker, attempts=1)
    last = AIJob.objects.create(kind="ping", state="running", worker=worker, attempts=3)

    assert run("reap") == 2

    first.refresh_from_db()
    last.refresh_from_db()
    assert (first.state, first.worker_id, last.state) == ("queued", None, "failed")
    assert run("requeue", str(worker.pk)) == 0


def test_a_job_for_one_server_does_not_wait_for_ever():
    worker = AIWorker.objects.create(name="w", state="active")
    job = AIJob.objects.create(kind="ping", target=worker)
    AIJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(minutes=2))

    assert run("expire") == 1


def test_a_model_call_is_handed_out_with_its_provider():
    worker = AIWorker.objects.create(name="w", state="active")
    provider = AIProvider.objects.create(name="p", base_url="https://ai.example.test", api_key="sealed")
    job = AIJob.objects.create(kind="chat", provider=provider)

    assert run("claim", str(worker.pk)) == [(str(job.pk), "chat", "{}", "https://ai.example.test", "sealed")]

    AIProvider.objects.update(enabled=False)
    AIJob.objects.create(kind="chat", provider=provider)
    assert run("claim", str(worker.pk)) == []
    assert run("expire") == 1
