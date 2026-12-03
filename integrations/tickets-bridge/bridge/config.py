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
    # Hardest ticket (1 to 5) this person gets automatically.
    max_difficulty: int = Field(default=5, ge=1, le=5)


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
    # Used for this kind of ticket when no rule gives something more specific.
    estimate: str | None = None
    difficulty: int | None = None


class Estimate(BaseModel):
    """Estimated time to resolve a ticket, shown as a label.

    Plane has its own "Estimate" field, but its public API does not expose it.
    """

    key: str
    name: str
    label: str
    color: str = "#14b8a6"
    description: str = ""


class Difficulty(BaseModel):
    """How hard a ticket is, from 1 (anyone can do it) to 5 (a project for an expert)."""

    level: int = Field(ge=1, le=5)
    label: str
    color: str = "#eab308"
    description: str = ""


class QuickTasks(BaseModel):
    """Easy and short tickets get this priority, unless a rule already decided one."""

    max_difficulty: int = Field(ge=1, le=5)
    max_estimate: str
    priority: Priority = "high"


class Rule(BaseModel):
    """Keyword rule: if any keyword appears in the ticket, apply the rest.

    With ``and_keywords``, at least one of those has to appear too.
    """

    keywords: list[str]
    and_keywords: list[str] = Field(default_factory=list)
    team: str | None = None
    category: str | None = None
    priority: Priority | None = None
    estimate: str | None = None
    difficulty: int | None = None
    # Skills the ticket needs: whoever has them in the chosen team goes first.
    skills: list[str] = Field(default_factory=list)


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
    # From shortest to longest. Empty turns estimates off.
    estimates: list[Estimate] = Field(default_factory=list)
    # From easiest to hardest. Empty turns difficulty off.
    difficulties: list[Difficulty] = Field(default_factory=list)
    rules: list[Rule] = Field(default_factory=list)
    default_team: str
    default_priority: Priority = "medium"
    default_estimate: str | None = None
    default_difficulty: int | None = None
    quick_tasks: QuickTasks | None = None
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
        estimate_keys = {e.key for e in self.estimates}
        if len(estimate_keys) != len(self.estimates):
            raise ValueError("estimate keys must be unique")
        used = [self.default_estimate, *(c.estimate for c in self.categories), *(r.estimate for r in self.rules)]
        if self.quick_tasks:
            used.append(self.quick_tasks.max_estimate)
        for key in used:
            if key and key not in estimate_keys:
                raise ValueError(f"unknown estimate '{key}'")
        levels = {d.level for d in self.difficulties}
        if len(levels) != len(self.difficulties):
            raise ValueError("difficulty levels must be unique")
        for level in [
            self.default_difficulty,
            *(c.difficulty for c in self.categories),
            *(r.difficulty for r in self.rules),
        ]:
            if level is not None and level not in levels:
                raise ValueError(f"unknown difficulty '{level}'")
        return self

    def team(self, key: str) -> Team:
        return next(t for t in self.teams if t.key == key)

    def category(self, key: str) -> Category:
        return next(c for c in self.categories if c.key == key)

    def estimate(self, key: str) -> Estimate:
        return next(e for e in self.estimates if e.key == key)

    def difficulty(self, level: int) -> Difficulty:
        return next(d for d in self.difficulties if d.level == level)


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
