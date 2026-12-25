# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The tables whose changes become domain events, and which columns count."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TableSpec:
    table: str
    entity: str
    tracked: tuple[str, ...]
    masked: tuple[str, ...] = ()
    project_column: str | None = "project_id"
    row_filter: str | None = None


TABLES: tuple[TableSpec, ...] = (
    TableSpec(
        table="issues",
        entity="work_item",
        tracked=(
            "name",
            "state_id",
            "priority",
            "parent_id",
            "start_date",
            "target_date",
            "estimate_point_id",
            "type_id",
            "point",
            "archived_at",
            "completed_at",
            "is_draft",
        ),
        masked=("description_html", "agent_instructions_html", "technical_notes_html"),
    ),
    TableSpec(table="issue_assignees", entity="work_item_assignee", tracked=("issue_id", "assignee_id")),
    TableSpec(table="issue_labels", entity="work_item_label", tracked=("issue_id", "label_id")),
    TableSpec(
        table="issue_comments",
        entity="comment",
        tracked=("issue_id", "actor_id", "access", "parent_id"),
        masked=("comment_html",),
    ),
    TableSpec(
        table="issue_relations",
        entity="relation",
        tracked=("issue_id", "related_issue_id", "relation_type"),
    ),
    TableSpec(table="issue_links", entity="link", tracked=("issue_id", "title"), masked=("url",)),
    TableSpec(
        table="file_assets",
        entity="attachment",
        tracked=("issue_id", "is_uploaded", "is_archived"),
        row_filter="entity_type = 'ISSUE_ATTACHMENT'",
    ),
    TableSpec(
        table="cycles",
        entity="cycle",
        tracked=("name", "start_date", "end_date", "owned_by_id", "archived_at"),
    ),
    TableSpec(table="cycle_issues", entity="cycle_item", tracked=("cycle_id", "issue_id")),
    TableSpec(
        table="modules",
        entity="module",
        tracked=("name", "status", "start_date", "target_date", "lead_id", "parent_id", "archived_at"),
    ),
    TableSpec(table="module_issues", entity="module_item", tracked=("module_id", "issue_id")),
    TableSpec(
        table="projects",
        entity="project",
        tracked=("name", "network", "project_lead_id", "default_assignee_id", "archived_at"),
        project_column="id",
    ),
    TableSpec(table="project_members", entity="project_member", tracked=("member_id", "role", "is_active")),
    TableSpec(
        table="workspace_members",
        entity="workspace_member",
        tracked=("member_id", "role", "workspace_role_id", "is_active"),
        project_column=None,
    ),
    TableSpec(table="intake_issues", entity="intake_item", tracked=("issue_id", "status", "snoozed_till")),
    TableSpec(
        table="pages",
        entity="page",
        tracked=("name", "access", "owned_by_id", "archived_at", "is_locked"),
        masked=("description_html",),
        project_column=None,
    ),
    TableSpec(
        table="issue_worklogs",
        entity="time_log",
        tracked=(
            "issue_id",
            "user_id",
            "start_time",
            "end_time",
            "duration_seconds",
            "is_running",
            "is_paused",
        ),
    ),
)
