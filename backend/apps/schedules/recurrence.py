"""Pure recurrence maths.

Kept free of Django models so the calendar rules can be unit tested directly. All dates
here are *local* dates in the schedule's timezone; converting to an instant happens in
`services.py`, which is also where the organization timezone is applied.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterator
from datetime import date, timedelta

from apps.schedules.constants import MAX_OCCURRENCES_PER_RUN, ScheduleFrequency


def first_on_or_after(start: date, weekday: int) -> date:
    """First date on or after `start` that falls on `weekday` (Monday = 0)."""
    delta = (weekday - start.weekday()) % 7
    return start + timedelta(days=delta)


def clamp_day_of_month(year: int, month: int, day: int) -> date:
    """A schedule for the 31st still fires in February, on the 28th or 29th."""
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last))


def add_months(anchor: date, months: int, day_of_month: int) -> date:
    total = anchor.month - 1 + months
    year = anchor.year + total // 12
    month = total % 12 + 1
    return clamp_day_of_month(year, month, day_of_month)


def iter_occurrences(
    *,
    frequency: str,
    start_date: date,
    end_date: date | None,
    window_start: date,
    window_end: date,
    weekday: int | None = None,
    day_of_month: int | None = None,
    interval_days: int | None = None,
    limit: int = MAX_OCCURRENCES_PER_RUN,
) -> Iterator[date]:
    """Yield occurrence dates that fall inside [window_start, window_end]."""
    if window_end < window_start:
        return
    hard_stop = min(window_end, end_date) if end_date else window_end
    if hard_stop < start_date:
        return

    produced = 0
    for occurrence in _walk(
        frequency=frequency,
        start_date=start_date,
        weekday=weekday,
        day_of_month=day_of_month,
        interval_days=interval_days,
        hard_stop=hard_stop,
    ):
        if occurrence > hard_stop:
            return
        if occurrence >= window_start:
            yield occurrence
            produced += 1
            if produced >= limit:
                return


def _walk(
    *,
    frequency: str,
    start_date: date,
    weekday: int | None,
    day_of_month: int | None,
    interval_days: int | None,
    hard_stop: date,
) -> Iterator[date]:
    guard = 0
    max_iterations = 5000

    if frequency == ScheduleFrequency.MONTHLY:
        day = day_of_month or start_date.day
        current = clamp_day_of_month(start_date.year, start_date.month, day)
        if current < start_date:
            current = add_months(current, 1, day)
        while current <= hard_stop and guard < max_iterations:
            yield current
            guard += 1
            current = add_months(current, 1, day)
        return

    if frequency in {ScheduleFrequency.WEEKLY, ScheduleFrequency.BIWEEKLY}:
        step = 7 if frequency == ScheduleFrequency.WEEKLY else 14
        current = first_on_or_after(start_date, weekday) if weekday is not None else start_date
    else:
        step = max(int(interval_days or 7), 1)
        current = start_date

    while current <= hard_stop and guard < max_iterations:
        yield current
        guard += 1
        current = current + timedelta(days=step)


def period_key(occurrence: date) -> str:
    """Stable identifier for one occurrence, used for idempotent generation."""
    return occurrence.isoformat()


def describe(
    *,
    frequency: str,
    weekday: int | None,
    day_of_month: int | None,
    interval_days: int | None,
) -> str:
    day_names = dict(
        zip(
            range(7),
            ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
        )
    )
    if frequency == ScheduleFrequency.WEEKLY:
        return f"Every {day_names.get(weekday, 'week')}"
    if frequency == ScheduleFrequency.BIWEEKLY:
        return f"Every second {day_names.get(weekday, 'week')}"
    if frequency == ScheduleFrequency.MONTHLY:
        return f"Monthly on day {day_of_month or 1}"
    return f"Every {interval_days or 7} days"
