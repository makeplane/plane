# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Celery has to replace the entrypoint shell.

Docker sends the stop signal to the container's first process only. A shell
there does not pass it on, so Celery would be killed in the middle of its tasks.
"""

import os
import subprocess
from pathlib import Path

import pytest

BIN_DIR = Path(__file__).resolve().parents[3] / "bin"


@pytest.mark.unit
@pytest.mark.parametrize("script", ["docker-entrypoint-worker.sh", "docker-entrypoint-beat.sh"])
def test_celery_replaces_the_entrypoint_shell(tmp_path, script):
    # Stand-ins for the two commands the script runs; celery reports its own process id
    for name, body in {"python": "exit 0", "celery": "echo $$"}.items():
        command = tmp_path / name
        command.write_text(f"#!/bin/sh\n{body}\n")
        command.chmod(0o755)

    process = subprocess.Popen(
        [str(BIN_DIR / script)],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        stdout=subprocess.PIPE,
        text=True,
    )
    output, _ = process.communicate(timeout=30)

    assert process.returncode == 0
    assert int(output) == process.pid
