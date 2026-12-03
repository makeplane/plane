# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from __future__ import annotations

from pathlib import Path

import pytest

from bridge.config import BridgeConfig, load_config
from bridge.plane_client import PlaneClient

from .fake_plane import FakePlane

EXAMPLE_CONFIG = Path(__file__).resolve().parent.parent / "config.example.yaml"


@pytest.fixture
def config() -> BridgeConfig:
    cfg = load_config(EXAMPLE_CONFIG)
    cfg.workspace_slug = "tienda"
    return cfg


@pytest.fixture
def plane(config: BridgeConfig) -> FakePlane:
    emails = [m.email for t in config.teams for m in t.members]
    return FakePlane(slug="tienda", members=emails)


@pytest.fixture
def client(plane: FakePlane) -> PlaneClient:
    return PlaneClient("http://plane.local", "test-key", "tienda", transport=plane.transport)
