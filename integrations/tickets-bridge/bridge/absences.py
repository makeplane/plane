# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""entiende las fechas que una persona le escribe al bot para avisar que no va a estar."""

from __future__ import annotations

import re
from datetime import date, timedelta

from .config import Absence
from .keywords import normalize

_DATE = re.compile(r"\b(hoy|manana|\d{1,2}[/-]\d{1,2}(?:[/-]\d{4})?)\b")


def _parse(word: str, today: date) -> tuple[date, bool]:
    """la fecha y si trae el año escrito. sin año, es el actual."""
    if word in ("hoy", "manana"):
        return today + timedelta(days=word == "manana"), True
    day, month, *year = map(int, re.split("[/-]", word))
    return date(year[0] if year else today.year, month, day), bool(year)


# vacaciones cargadas por telegram con /ausente (también se pueden poner en config.yaml con away).
# quien está ausente no recibe tickets nuevos
def parse_absence(text: str, today: date) -> Absence | None:
    """ "10/12 al 20/12", "hasta el 20/12", "mañana" o "hoy". devuelve None si no se entiende o ya pasó."""
    normalized = normalize(text)
    found = _DATE.findall(normalized)
    # si sobra algún número, mejor preguntar que anotar cualquier cosa
    if not 1 <= len(found) <= 2 or re.search(r"\d", _DATE.sub("", normalized)):
        return None
    try:
        (end, end_fixed), (start, start_fixed) = _parse(found[-1], today), _parse(found[0], today)
        if len(found) == 1 and "hasta" in normalized.split():
            start, start_fixed = today, True
        # sin año escrito: "28/12 al 5/1" termina el año que viene, y "2/1 al 10/1" en diciembre es todo del que viene
        if not end_fixed and end < start:
            end = end.replace(year=end.year + 1)
        if not end_fixed and end < today:
            end = end.replace(year=end.year + 1)
            start = start if start_fixed else start.replace(year=start.year + 1)
    except ValueError:
        return None
    return Absence(start=start, end=end) if today <= end and start <= end else None


def describe(absence: Absence) -> str:
    if absence.start == absence.end:
        return f"el {absence.start:%d/%m/%Y}"
    return f"del {absence.start:%d/%m/%Y} al {absence.end:%d/%m/%Y}"
