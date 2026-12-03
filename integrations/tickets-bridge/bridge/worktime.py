# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""cuenta horas laborales, para no avisar de madrugada ni sumar el fin de semana."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import WorkHours


def local(schedule: WorkHours, moment: datetime) -> datetime:
    return moment.astimezone(ZoneInfo(schedule.timezone))


def is_working(schedule: WorkHours, moment: datetime) -> bool:
    here = local(schedule, moment)
    return here.isoweekday() in schedule.days and schedule.start <= here.time() < schedule.end


def hours_per_day(schedule: WorkHours) -> float:
    start, end = schedule.start, schedule.end
    return (end.hour - start.hour) + (end.minute - start.minute) / 60


def work_hours_between(schedule: WorkHours, start: datetime, end: datetime) -> float:
    begin, finish = local(schedule, start), local(schedule, end)
    total = timedelta()
    day = begin.date()
    while day <= finish.date():
        if day.isoweekday() in schedule.days:
            opens = datetime.combine(day, schedule.start, begin.tzinfo)
            closes = datetime.combine(day, schedule.end, begin.tzinfo)
            total += max(min(closes, finish) - max(opens, begin), timedelta())
        day += timedelta(days=1)
    return total.total_seconds() / 3600


def human_hours(schedule: WorkHours, hours: float) -> str:
    """0.1 -> "6 minutos"; 1.5 -> "1,5 horas"; con jornadas de 9 horas, 27 -> "3 días"."""
    if hours < 1:
        minutes = round(hours * 60)
        return f"{minutes} minuto{'' if minutes == 1 else 's'}"
    per_day = hours_per_day(schedule)
    value, unit = (hours / per_day, "día") if hours >= per_day else (hours, "hora")
    number = f"{value:.1f}".removesuffix(".0").replace(".", ",")
    return f"{number} {unit}{'' if number == '1' else 's'}"
