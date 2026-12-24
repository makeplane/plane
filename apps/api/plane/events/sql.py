# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Install and drop the PostgreSQL row triggers described by the registry."""

import re

from django.conf import settings
from django.db import transaction

from plane.events.registry import TABLES, TableSpec

_SQL_WORDS = {"and", "or", "not", "is", "null", "in", "true", "false"}


def _qualify(expression: str, alias: str) -> str:
    """Prefix bare column names with OLD/NEW, leaving quoted strings alone."""

    def qualify_part(part: str) -> str:
        return re.sub(
            r"\b[a-z_][a-z0-9_]*\b",
            lambda match: match.group(0) if match.group(0).lower() in _SQL_WORDS else f"{alias}.{match.group(0)}",
            part,
        )

    parts = expression.split("'")
    for index in range(0, len(parts), 2):
        parts[index] = qualify_part(parts[index])
    return "'".join(parts)


def _jsonb_object(alias: str, columns: tuple[str, ...]) -> str:
    pairs = ", ".join(f"'{column}', {alias}.{column}" for column in columns)
    return f"jsonb_build_object({pairs})"


def _text_array(columns: tuple[str, ...]) -> str:
    values = ", ".join(f"'{column}'" for column in columns)
    return f"ARRAY[{values}]::text[]"


def _project_value(spec: TableSpec, alias: str) -> str:
    if spec.project_column is None:
        return "NULL::uuid"
    return f"{alias}.{spec.project_column}"


def _function_sql(spec: TableSpec) -> str:
    table = spec.table
    entity = spec.entity
    tracked = spec.tracked
    old_tracked = _jsonb_object("OLD", tracked)
    new_tracked = _jsonb_object("NEW", tracked)
    tracked_array = _text_array(tracked)

    filter_sql = ""
    if spec.row_filter:
        old_filter = _qualify(spec.row_filter, "OLD")
        new_filter = _qualify(spec.row_filter, "NEW")
        filter_sql = f"""    IF TG_OP = 'DELETE' THEN
        IF NOT ({old_filter}) THEN
            RETURN NULL;
        END IF;
    ELSE
        IF NOT ({new_filter}) THEN
            RETURN NULL;
        END IF;
    END IF;
"""

    changed_cases = ",\n            ".join(
        f"CASE WHEN OLD.{column} IS DISTINCT FROM NEW.{column} THEN '{column}' END"
        for column in (*spec.tracked, *spec.masked)
    )
    update_assignments = []
    for column in tracked:
        update_assignments.extend(
            [
                f"            IF OLD.{column} IS DISTINCT FROM NEW.{column} THEN",
                f"                v_previous := v_previous || jsonb_build_object('{column}', OLD.{column});",
                f"                v_current := v_current || jsonb_build_object('{column}', NEW.{column});",
                "            END IF;",
            ]
        )
    update_assignments_sql = "\n".join(update_assignments)

    return f"""CREATE OR REPLACE FUNCTION plane_event_{table}() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_type text;
    v_workspace_id uuid;
    v_project_id uuid;
    v_entity_id uuid;
    v_previous jsonb := '{{}}'::jsonb;
    v_current jsonb := '{{}}'::jsonb;
    v_changed_fields text[] := ARRAY[]::text[];
    v_actor_type text;
    v_actor_id uuid;
    v_origin text;
    v_correlation_id uuid;
    v_causation_id uuid;
    v_chain_depth smallint;
BEGIN
    v_actor_type := COALESCE(NULLIF(current_setting('plane.actor_type', true), ''), 'SYSTEM');
    v_actor_id := NULLIF(current_setting('plane.actor_id', true), '')::uuid;
    v_origin := COALESCE(NULLIF(current_setting('plane.origin', true), ''), 'system');
    v_correlation_id := NULLIF(current_setting('plane.correlation_id', true), '')::uuid;
    v_causation_id := NULLIF(current_setting('plane.causation_id', true), '')::uuid;
    v_chain_depth := COALESCE(NULLIF(current_setting('plane.chain_depth', true), '')::smallint, 0);

{filter_sql}    IF TG_OP = 'DELETE' THEN
        v_workspace_id := OLD.workspace_id;
        v_project_id := {_project_value(spec, "OLD")};
        v_entity_id := OLD.id;
    ELSE
        v_workspace_id := NEW.workspace_id;
        v_project_id := {_project_value(spec, "NEW")};
        v_entity_id := NEW.id;
    END IF;

    IF TG_OP = 'INSERT' THEN
        v_type := '{entity}.created';
        v_current := {new_tracked};
        v_changed_fields := {tracked_array};
    ELSIF TG_OP = 'UPDATE' THEN
        IF OLD.deleted_at IS NULL AND NEW.deleted_at IS NOT NULL THEN
            v_type := '{entity}.deleted';
            v_previous := {old_tracked};
            v_changed_fields := {tracked_array};
        ELSIF OLD.deleted_at IS NOT NULL AND NEW.deleted_at IS NULL THEN
            v_type := '{entity}.restored';
            v_current := {new_tracked};
            v_changed_fields := {tracked_array};
        ELSIF OLD.deleted_at IS NOT NULL THEN
            RETURN NULL;
        ELSE
            v_changed_fields := array_remove(ARRAY[
                {changed_cases}
            ], NULL::text);
            IF cardinality(v_changed_fields) = 0 THEN
                RETURN NULL;
            END IF;
{update_assignments_sql}
            v_type := '{entity}.updated';
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        IF OLD.deleted_at IS NOT NULL THEN
            RETURN NULL;
        END IF;
        v_type := '{entity}.deleted';
        v_previous := {old_tracked};
        v_changed_fields := {tracked_array};
    END IF;

    IF v_type IS NULL THEN
        RETURN NULL;
    END IF;

    INSERT INTO domain_events (
        type, workspace_id, project_id, entity_type, entity_id,
        actor_type, actor_id, origin, previous, current, changed_fields,
        correlation_id, causation_event_id, chain_depth
    ) VALUES (
        v_type, v_workspace_id, v_project_id, '{entity}', v_entity_id,
        v_actor_type, v_actor_id, v_origin, v_previous, v_current, v_changed_fields,
        v_correlation_id, v_causation_id, v_chain_depth
    );
    RETURN NULL;
END;
$$;"""


def _trigger_name(spec: TableSpec) -> str:
    return f"plane_event_{spec.table}"


def _columns(connection, cursor, table: str) -> set[str]:
    return {column.name for column in connection.introspection.get_table_description(cursor, table)}


def _is_ready(spec: TableSpec, columns: set[str]) -> bool:
    required = {*spec.tracked, *spec.masked, "id", "workspace_id", "deleted_at"}
    if spec.project_column:
        required.add(spec.project_column)
    return required <= columns


def _apply(connection, create: bool) -> None:
    """One transaction per table: replacing a live trigger leaves no gap, and no two locks are held."""
    with connection.cursor() as cursor:
        tables = set(connection.introspection.table_names(cursor))
        # a database migrated to before the outbox exists must not keep triggers writing to it
        create = create and "domain_events" in tables
        for spec in TABLES:
            if spec.table not in tables:
                continue
            ready = create and _is_ready(spec, _columns(connection, cursor, spec.table))
            with transaction.atomic(using=connection.alias):
                cursor.execute(f"DROP TRIGGER IF EXISTS {_trigger_name(spec)} ON {spec.table}")
                if ready:
                    cursor.execute(_function_sql(spec))
                    cursor.execute(
                        f"CREATE TRIGGER {_trigger_name(spec)} AFTER INSERT OR UPDATE OR DELETE ON {spec.table} "
                        f"FOR EACH ROW EXECUTE FUNCTION plane_event_{spec.table}()"
                    )
                else:
                    cursor.execute(f"DROP FUNCTION IF EXISTS plane_event_{spec.table}()")


def install(connection) -> None:
    """Create (or replace) the function and trigger of every table that is ready. Safe to call again."""
    _apply(connection, create=True)


def drop(connection) -> None:
    """Remove every trigger and function. Safe to call when already absent."""
    _apply(connection, create=False)


def sync(connection) -> None:
    """Bring the database in line with the switch."""
    _apply(connection, create=getattr(settings, "DOMAIN_EVENTS_ENABLED", True))
