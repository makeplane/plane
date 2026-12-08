# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for the instance version reported by register_instance."""

import json

import pytest

from plane.license.management.commands.register_instance import Command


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
