# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Configuration for the tickets bridge.

Everything a team may want to customize lives in a YAML file (see
``config.example.yaml``): teams, members and their skills, categories,
keyword rules and notifications. Secrets come from environment variables.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

Priority = Literal["urgent", "high", "medium", "low", "none"]


class Member(BaseModel):
    email: str
    skills: list[str] = Field(default_factory=list)
    # Open tickets above which the member is not picked automatically.
    max_open: int = 8


class Team(BaseModel):
    key: str
    name: str
    label: str
    color: str = "#3f76ff"
    description: str = ""
    members: list[Member] = Field(default_factory=list)


class Category(BaseModel):
    key: str
    label: str
    color: str = "#a3a3a3"
    description: str = ""


class Rule(BaseModel):
    """Keyword rule: if any keyword appears in the ticket, apply the rest."""

    keywords: list[str]
    team: str | None = None
    category: str | None = None
    priority: Priority | None = None


class StateDef(BaseModel):
    name: str
    group: Literal["backlog", "unstarted", "started", "completed", "cancelled"]
    color: str = "#a3a3a3"


class ProjectConfig(BaseModel):
    name: str = "Tickets"
    identifier: str = "TCK"
    description: str = "Tickets internos entre equipos"
    states: list[StateDef] = Field(default_factory=list)


class Notifications(BaseModel):
    # slack, google_chat and mattermost accept {"text": ...}; discord uses {"content": ...}
    kind: Literal["none", "slack", "discord", "google_chat", "mattermost"] = "none"
    notify_on: list[Literal["created", "urgent", "completed"]] = Field(default_factory=lambda: ["created", "urgent"])


class AIConfig(BaseModel):
    enabled: bool = True
    model: str = "claude-opus-5-5"
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    extra_instructions: str = ""


class BridgeConfig(BaseModel):
    workspace_slug: str
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    teams: list[Team]
    categories: list[Category] = Field(default_factory=list)
    rules: list[Rule] = Field(default_factory=list)
    default_team: str
    default_priority: Priority = "medium"
    auto_assign: bool = True
    comment_on_triage: bool = True
    notifications: Notifications = Field(default_factory=Notifications)
    ai: AIConfig = Field(default_factory=AIConfig)

    @model_validator(mode="after")
    def _check_references(self) -> BridgeConfig:
        team_keys = {t.key for t in self.teams}
        category_keys = {c.key for c in self.categories}
        if len(team_keys) != len(self.teams):
            raise ValueError("team keys must be unique")
        if self.default_team not in team_keys:
            raise ValueError(f"default_team '{self.default_team}' is not a team key")
        for rule in self.rules:
            if rule.team and rule.team not in team_keys:
                raise ValueError(f"rule references unknown team '{rule.team}'")
            if rule.category and rule.category not in category_keys:
                raise ValueError(f"rule references unknown category '{rule.category}'")
        return self

    def team(self, key: str) -> Team:
        return next(t for t in self.teams if t.key == key)

    def category(self, key: str) -> Category:
        return next(c for c in self.categories if c.key == key)


class Settings(BaseModel):
    """Values that come from the environment (secrets and URLs)."""

    plane_base_url: str
    plane_api_key: str
    webhook_secret: str = ""
    chat_webhook_url: str = ""
    config_path: str = "config.yaml"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            plane_base_url=os.environ.get("PLANE_BASE_URL", "http://localhost").rstrip("/"),
            plane_api_key=os.environ.get("PLANE_API_KEY", ""),
            webhook_secret=os.environ.get("PLANE_WEBHOOK_SECRET", ""),
            chat_webhook_url=os.environ.get("CHAT_WEBHOOK_URL", ""),
            config_path=os.environ.get("BRIDGE_CONFIG", "config.yaml"),
        )


def load_config(path: str | Path) -> BridgeConfig:
    with open(path, encoding="utf-8") as fh:
        return BridgeConfig.model_validate(yaml.safe_load(fh))
