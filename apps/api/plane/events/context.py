# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tell the database who is writing and why, so the event triggers can record it.

The six ``plane.*`` settings are sent only ahead of a write: requests that only read cost nothing.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace

from crum import get_current_user
from django.db import DatabaseError, connections

SETTINGS = ("actor_type", "actor_id", "origin", "correlation_id", "causation_id", "chain_depth")
_SET_SQL = "SELECT " + ", ".join(f"set_config('plane.{name}', %s, false)" for name in SETTINGS)
_BLANK = ("",) * len(SETTINGS)


@dataclass(frozen=True)
class EventContext:
    origin: str
    actor_type: str | None = None
    actor_id: object = None
    correlation_id: object = None
    causation_id: object = None
    chain_depth: int = 0


class _State:
    """What the outermost context knows about the connection it writes through."""

    def __init__(self):
        self.context = None
        self.applied = None  # (raw connection, values), kept only when a rollback cannot undo it
        self.dirty = False
        self.resolving = False


_current: ContextVar[_State | None] = ContextVar("plane_event_context", default=None)


def _values(context: EventContext) -> tuple[str, ...]:
    actor_type, actor_id = context.actor_type, context.actor_id
    if actor_type is None:
        user = get_current_user()
        if user is not None and user.is_authenticated:
            actor_type, actor_id = "USER", user.pk
        else:
            actor_type = "SYSTEM"
    values = (actor_type, actor_id, context.origin, context.correlation_id, context.causation_id, context.chain_depth)
    return tuple("" if value is None else str(value) for value in values)


def _send(connection, values: tuple[str, ...]) -> None:
    # the raw cursor: this statement is not the application's and must not pass through the wrapper
    with connection.connection.cursor() as cursor:
        cursor.execute(_SET_SQL, values)


def _is_write(sql) -> bool:
    return str(sql).lstrip()[:6].upper().startswith(("INSERT", "UPDATE", "DELETE", "WITH"))


def _before_statement(execute, sql, params, many, context):
    state = _current.get()
    # resolving the user can itself run queries, hence the guard
    if state is not None and not state.resolving and _is_write(sql):
        connection = context["connection"]
        state.resolving = True
        try:
            values = _values(state.context)
        finally:
            state.resolving = False
        key = (connection.connection, values)
        if state.applied != key:
            _send(connection, values)
            state.dirty = True
            state.applied = key if connection.get_autocommit() else None
    return execute(sql, params, many, context)


@contextmanager
def event_context(
    *,
    origin: str,
    actor_type: str | None = None,
    actor_id=None,
    correlation_id=None,
    causation_id=None,
    chain_depth: int = 0,
):
    """Label every write made inside the block. Contexts nest; the inner one wins while it lasts."""
    context = EventContext(origin, actor_type, actor_id, correlation_id, causation_id, chain_depth)
    state = _current.get()
    if state is not None:
        outer = state.context
        state.context = replace(context, correlation_id=context.correlation_id or outer.correlation_id)
        try:
            yield
        finally:
            state.context = outer
        return

    connection = connections["default"]
    state = _State()
    state.context = context
    token = _current.set(state)
    try:
        with connection.execute_wrapper(_before_statement):
            yield
    finally:
        _current.reset(token)
        if state.dirty and connection.connection is not None:
            try:
                _send(connection, _BLANK)
            except (DatabaseError, connection.Database.Error):
                # a broken transaction rolls the settings back by itself
                pass
