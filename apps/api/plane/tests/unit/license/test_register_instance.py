# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for register_instance."""

import json
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import OperationalError, connection, transaction
from django.utils import timezone

from plane.license.management.commands import register_instance
from plane.license.management.commands.register_instance import Command
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration


@pytest.mark.unit
@pytest.mark.parametrize(
    ("app_version", "expected"),
    [
        ("v1.5.2", "1.5.2"),
        ("v1.5.2-rc1", "1.5.2-rc1"),
        ("1.5.2", "1.5.2"),
        ("vnext", "vnext"),
    ],
)
def test_current_version_comes_from_app_version(monkeypatch, app_version, expected):
    monkeypatch.setenv("APP_VERSION", app_version)
    assert Command().check_for_current_version() == expected


@pytest.mark.unit
@pytest.mark.parametrize("app_version", [None, "", "  "])
def test_current_version_is_empty_without_app_version(monkeypatch, tmp_path, app_version):
    if app_version is None:
        monkeypatch.delenv("APP_VERSION", raising=False)
    else:
        monkeypatch.setenv("APP_VERSION", app_version)
    # A package.json in the working directory must not be used as the version.
    (tmp_path / "package.json").write_text(json.dumps({"version": "9.8.7"}))
    monkeypatch.chdir(tmp_path)
    assert Command().check_for_current_version() == ""


@pytest.fixture
def pending_instance():
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
    )


def run_command(during_version_check=lambda: None):
    """Run the command, with a callback while it looks up the latest version, and return its output."""

    def check_for_latest_version(_command, fallback_version):
        during_version_check()
        return fallback_version

    out = StringIO()
    with (
        patch.object(Command, "check_for_latest_version", check_for_latest_version),
        patch.object(register_instance.push_instance_metrics, "delay"),
    ):
        call_command("register_instance", "machine-signature", stdout=out)
    return out.getvalue()


def in_other_connection(function):
    def run():
        try:
            return function()
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(run).result(timeout=20)


@pytest.mark.unit
@pytest.mark.django_db
def test_setup_that_completes_during_the_command_stays_complete(pending_instance, create_user):
    def complete_setup():
        InstanceAdmin.objects.create(user=create_user, instance=pending_instance)
        Instance.objects.update(is_setup_done=True, instance_name="Example")

    output = run_command(during_version_check=complete_setup)

    assert "Setup token" not in output
    assert not InstanceConfiguration.objects.exists()
    pending_instance.refresh_from_db()
    assert pending_instance.is_setup_done
    assert pending_instance.instance_name == "Example"


@pytest.mark.unit
@pytest.mark.django_db(transaction=True)
def test_token_is_created_under_the_row_lock_of_setup(pending_instance):
    create_token = register_instance.get_or_create_setup_token
    setup_has_to_wait = []

    def lock_is_taken():
        try:
            with transaction.atomic():
                Instance.objects.select_for_update(nowait=True).get(pk=pending_instance.pk)
            return False
        except OperationalError:
            return True

    def check_lock_and_create_token():
        setup_has_to_wait.append(in_other_connection(lock_is_taken))
        return create_token()

    with patch.object(register_instance, "get_or_create_setup_token", check_lock_and_create_token):
        assert "Setup token" in run_command()

    assert setup_has_to_wait == [True]


@pytest.mark.unit
@pytest.mark.django_db(transaction=True)
def test_replicas_that_start_together_register_one_instance():
    both_started = Barrier(2, timeout=20)

    def start(_replica):
        try:
            return call_command("register_instance", "machine-signature", stdout=StringIO())
        finally:
            connection.close()

    def check_for_latest_version(_command, fallback_version):
        both_started.wait()
        return fallback_version

    with (
        patch.object(Command, "check_for_latest_version", check_for_latest_version),
        patch.object(register_instance.push_instance_metrics, "delay"),
        ThreadPoolExecutor(max_workers=2) as pool,
    ):
        list(pool.map(start, range(2)))

    assert Instance.objects.count() == 1
    assert InstanceConfiguration.objects.count() == 1
