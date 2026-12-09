# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""memoria del servicio en un archivo sqlite.

plane guarda los tickets, pero no qué había decidido el servicio en cada uno. con eso se sabe si
alguien lo corrigió, cuánto tardó y si ya se avisó que estaba olvidado.
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .config import Absence

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    sequence_id INTEGER,
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    team TEXT NOT NULL,            -- lo que decidió el servicio
    category TEXT,
    estimate TEXT,
    final_team TEXT NOT NULL,      -- lo que tiene ahora, después de las correcciones
    final_category TEXT,
    duplicate_of TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    closed INTEGER NOT NULL DEFAULT 0,
    reminders INTEGER NOT NULL DEFAULT 0,
    first_response_at TEXT,        -- el primer comentario de alguien que no es quien lo pidió
    resolution TEXT                -- cómo se resolvió, contado por quien lo cerró
);
CREATE TABLE IF NOT EXISTS suggestions (
    word TEXT NOT NULL,
    field TEXT NOT NULL,           -- team o category
    target TEXT NOT NULL,
    item_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    PRIMARY KEY (word, field, target)
);
CREATE TABLE IF NOT EXISTS absences (email TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- qué contestó quien pidió el ticket cuando se resolvió. se pregunta de nuevo cada vez que se resuelve
CREATE TABLE IF NOT EXISTS feedback (
    ticket_id TEXT PRIMARY KEY,
    asked_at TEXT NOT NULL,
    good INTEGER,                  -- 1 quedó bien, 0 sigue igual, vacío todavía no contestó
    answered_at TEXT
);
-- quienes pidieron lo mismo y se sumaron a un ticket que ya estaba, en vez de crear otro
CREATE TABLE IF NOT EXISTS followers (
    ticket_id TEXT NOT NULL,
    person TEXT NOT NULL,
    PRIMARY KEY (ticket_id, person)
);
-- la portada de cada tarjeta del tablero: un color, un degradé o una imagen del ticket
CREATE TABLE IF NOT EXISTS covers (
    ticket_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,            -- color, gradient o image
    value TEXT NOT NULL,
    person TEXT NOT NULL,          -- quién la puso
    updated_at TEXT NOT NULL
);
-- el fondo de todo el sistema que eligió cada persona. solo lo ve ella
CREATE TABLE IF NOT EXISTS backgrounds (
    person TEXT PRIMARY KEY,
    kind TEXT NOT NULL,            -- color, gradient o image
    value TEXT NOT NULL,           -- el color o el degradé; en las fotos, cuándo se subió
    image BLOB,
    mime TEXT,
    updated_at TEXT NOT NULL
);
"""


@dataclass
class Ticket:
    id: str
    sequence_id: int | None
    name: str
    text: str
    team: str
    category: str | None
    estimate: str | None
    final_team: str
    final_category: str | None
    created_at: datetime
    duplicate_of: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    closed: bool = False
    reminders: int = 0
    first_response_at: datetime | None = None
    resolution: str | None = None


@dataclass
class Feedback:
    ticket_id: str
    asked_at: datetime
    good: bool | None = None
    answered_at: datetime | None = None


@dataclass
class Suggestion:
    word: str
    field: str
    target: str
    item_id: str | None
    status: str


DATES = ("created_at", "started_at", "completed_at", "first_response_at")


def _save(value: Any) -> Any:
    return value.astimezone(UTC).isoformat() if isinstance(value, datetime) else value


def _ticket(row: sqlite3.Row) -> Ticket:
    data = dict(row)
    for key in DATES:
        data[key] = datetime.fromisoformat(data[key]) if data[key] else None
    data["closed"] = bool(data["closed"])
    return Ticket(**data)


# la base propia del servicio (sqlite, en /data/bridge.db dentro de docker): palabras aprendidas,
# vacaciones, respuestas de conformidad y todo lo que hace falta recordar. no toca la base de plane
class Store:
    def __init__(self, path: str = ":memory:"):
        # lo usan a la vez los webhooks y el reloj, por eso cada operación va con candado
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        """una base creada con una versión anterior no tiene las columnas nuevas: se agregan vacías."""
        found = {row["name"] for row in self._db.execute("PRAGMA table_info(tickets)")}
        for column in ("first_response_at", "resolution"):
            if column not in found:
                self._db.execute(f"ALTER TABLE tickets ADD COLUMN {column} TEXT")

    def _run(self, sql: str, *params: Any) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, [_save(p) for p in params]).fetchall()

    # -- tickets -------------------------------------------------------------------

    def add_ticket(self, ticket: Ticket) -> bool:
        """guarda el ticket; devuelve False si ya estaba, por ejemplo porque plane repitió el aviso."""
        data = vars(ticket)
        sql = f"INSERT OR IGNORE INTO tickets ({', '.join(data)}) VALUES ({', '.join('?' * len(data))}) RETURNING id"
        return bool(self._run(sql, *data.values()))

    def update_ticket(self, ticket_id: str, **changes: Any) -> None:
        if changes:
            fields = ", ".join(f"{key} = ?" for key in changes)
            self._run(f"UPDATE tickets SET {fields} WHERE id = ?", *changes.values(), ticket_id)

    def delete_ticket(self, ticket_id: str) -> None:
        self._run("DELETE FROM tickets WHERE id = ?", ticket_id)
        self._run("DELETE FROM followers WHERE ticket_id = ?", ticket_id)

    def ticket(self, ticket_id: str) -> Ticket | None:
        rows = self._run("SELECT * FROM tickets WHERE id = ?", ticket_id)
        return _ticket(rows[0]) if rows else None

    def tickets(self) -> list[Ticket]:
        return [_ticket(row) for row in self._run("SELECT * FROM tickets ORDER BY created_at")]

    # -- palabras propuestas -------------------------------------------------------

    def add_suggestion(self, word: str, field: str, target: str) -> None:
        self._run("INSERT OR IGNORE INTO suggestions (word, field, target) VALUES (?, ?, ?)", word, field, target)

    def update_suggestion(self, suggestion: Suggestion, **changes: Any) -> None:
        fields = ", ".join(f"{key} = ?" for key in changes)
        key = (suggestion.word, suggestion.field, suggestion.target)
        self._run(
            f"UPDATE suggestions SET {fields} WHERE word = ? AND field = ? AND target = ?", *changes.values(), *key
        )

    def delete_suggestion(self, word: str, field: str, target: str) -> None:
        self._run("DELETE FROM suggestions WHERE word = ? AND field = ? AND target = ?", word, field, target)

    def suggestions(self) -> list[Suggestion]:
        return [Suggestion(**dict(row)) for row in self._run("SELECT * FROM suggestions ORDER BY rowid")]

    # -- ausencias que las personas cargaron por telegram ----------------------------

    def add_absence(self, email: str, absence: Absence) -> None:
        days = absence.start.isoformat(), absence.end.isoformat()
        self._run("INSERT INTO absences (email, start, end) VALUES (?, ?, ?)", email.lower(), *days)

    def absences(self, email: str) -> list[Absence]:
        rows = self._run("SELECT start, end FROM absences WHERE email = ? ORDER BY start", email.lower())
        return [Absence(start=row["start"], end=row["end"]) for row in rows]

    def delete_absences(self, email: str) -> None:
        self._run("DELETE FROM absences WHERE email = ?", email.lower())

    # -- conformidad de quien pidió el ticket --------------------------------------

    def ask_feedback(self, ticket_id: str, at: datetime) -> None:
        """anota que se preguntó. borra la respuesta anterior: si se resolvió de nuevo, vale la nueva."""
        self._run(
            "INSERT OR REPLACE INTO feedback (ticket_id, asked_at, good, answered_at) VALUES (?, ?, NULL, NULL)",
            ticket_id,
            at,
        )

    def answer_feedback(self, ticket_id: str, good: bool, at: datetime) -> None:
        self._run(
            "INSERT INTO feedback (ticket_id, asked_at, good, answered_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (ticket_id) DO UPDATE SET good = excluded.good, answered_at = excluded.answered_at",
            ticket_id,
            at,
            int(good),
            at,
        )

    def feedback(self, ticket_id: str) -> Feedback | None:
        rows = self.all_feedback(ticket_id)
        return rows[0] if rows else None

    def all_feedback(self, ticket_id: str | None = None) -> list[Feedback]:
        where, params = ("WHERE ticket_id = ?", [ticket_id]) if ticket_id else ("", [])
        rows = self._run(f"SELECT * FROM feedback {where} ORDER BY asked_at", *params)
        return [
            Feedback(
                ticket_id=row["ticket_id"],
                asked_at=datetime.fromisoformat(row["asked_at"]),
                good=None if row["good"] is None else bool(row["good"]),
                answered_at=datetime.fromisoformat(row["answered_at"]) if row["answered_at"] else None,
            )
            for row in rows
        ]

    # -- quienes se sumaron ---------------------------------------------------------

    def add_follower(self, ticket_id: str, person: str) -> None:
        self._run("INSERT OR IGNORE INTO followers (ticket_id, person) VALUES (?, ?)", ticket_id, person)

    def followed_by(self, person: str) -> set[str]:
        return {row["ticket_id"] for row in self._run("SELECT ticket_id FROM followers WHERE person = ?", person)}

    # -- portadas -------------------------------------------------------------------

    def set_cover(self, ticket_id: str, kind: str, value: str, person: str, when: datetime) -> None:
        self._run(
            "INSERT OR REPLACE INTO covers (ticket_id, kind, value, person, updated_at) VALUES (?, ?, ?, ?, ?)",
            ticket_id,
            kind,
            value,
            person,
            when,
        )

    def delete_cover(self, ticket_id: str) -> None:
        self._run("DELETE FROM covers WHERE ticket_id = ?", ticket_id)

    def covers(self) -> dict[str, dict[str, str]]:
        rows = self._run("SELECT ticket_id, kind, value FROM covers")
        return {row["ticket_id"]: {"kind": row["kind"], "value": row["value"]} for row in rows}

    # -- fondos -------------------------------------------------------------------

    def set_background(
        self, person: str, kind: str, value: str, when: datetime, image: bytes | None = None, mime: str | None = None
    ) -> None:
        self._run(
            "INSERT OR REPLACE INTO backgrounds (person, kind, value, image, mime, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            person,
            kind,
            value,
            image,
            mime,
            when,
        )

    def delete_background(self, person: str) -> None:
        self._run("DELETE FROM backgrounds WHERE person = ?", person)

    def background(self, person: str) -> dict[str, str] | None:
        rows = self._run("SELECT kind, value FROM backgrounds WHERE person = ?", person)
        return {"kind": rows[0]["kind"], "value": rows[0]["value"]} if rows else None

    def background_image(self, person: str) -> tuple[bytes, str] | None:
        rows = self._run("SELECT image, mime FROM backgrounds WHERE person = ? AND kind = 'image'", person)
        return (bytes(rows[0]["image"]), rows[0]["mime"]) if rows and rows[0]["image"] else None

    def followers(self, ticket_id: str) -> list[str]:
        rows = self._run("SELECT person FROM followers WHERE ticket_id = ? ORDER BY rowid", ticket_id)
        return [row["person"] for row in rows]

    # -- datos sueltos -------------------------------------------------------------

    def get(self, key: str) -> str | None:
        rows = self._run("SELECT value FROM meta WHERE key = ?", key)
        return rows[0]["value"] if rows else None

    def set(self, key: str, value: str) -> None:
        self._run("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", key, value)

    def delete(self, key: str) -> None:
        self._run("DELETE FROM meta WHERE key = ?", key)
