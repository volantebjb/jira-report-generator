"""Report periods: one day, one week, one month, or a custom date range."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum


class PeriodKind(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    RANGE = "range"


@dataclass(frozen=True)
class Period:
    kind: PeriodKind
    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"period end {self.end} is before start {self.start}")

    @property
    def label(self) -> str:
        """Short name used in the sheet title and the file name."""
        match self.kind:
            case PeriodKind.DAY:
                return self.start.isoformat()
            case PeriodKind.WEEK:
                year, week, _ = self.end.isocalendar()
                return f"{year}-W{week:02d}"
            case PeriodKind.MONTH:
                return f"{self.start:%Y-%m}"
            case _:
                return f"{self.start.isoformat()}_{self.end.isoformat()}"

    @property
    def text(self) -> str:
        if self.start == self.end:
            return self.start.isoformat()
        return f"{self.start.isoformat()} to {self.end.isoformat()}"


def day(on: date) -> Period:
    return Period(PeriodKind.DAY, on, on)


def week(on: date, week_start: int = 0) -> Period:
    """The week that holds `on`. `week_start` is 0 for Monday up to 6 for Sunday."""
    start = on - timedelta(days=(on.weekday() - week_start) % 7)
    return Period(PeriodKind.WEEK, start, start + timedelta(days=6))


def month(on: date) -> Period:
    start = on.replace(day=1)
    next_month = (start + timedelta(days=32)).replace(day=1)
    return Period(PeriodKind.MONTH, start, next_month - timedelta(days=1))


def date_range(start: date, end: date) -> Period:
    return Period(PeriodKind.RANGE, start, end)


def previous(period: Period, week_start: int = 0) -> Period:
    """The period right before this one, of the same kind."""
    match period.kind:
        case PeriodKind.DAY:
            return day(period.start - timedelta(days=1))
        case PeriodKind.WEEK:
            return week(period.start - timedelta(days=1), week_start)
        case PeriodKind.MONTH:
            return month(period.start - timedelta(days=1))
        case _:
            length = period.end - period.start + timedelta(days=1)
            return date_range(period.start - length, period.start - timedelta(days=1))
