import dataclasses
import datetime

from app import visit_stats
from app.db import Opening, visit
from app.visit_stats import Bar


@dataclasses.dataclass
class OpeningStats:
    count: int
    scope_counts: dict[Opening.Scope, int]
    durations: list[datetime.timedelta]
    # Only of the openings that started, the others not having any visits yet
    totals: list[float]
    earliest_start: Opening | None
    latest_end: Opening | None
    hours: list[Bar]
    weekdays: list[Bar]
    months: list[Bar]

    @property
    def average_duration(self) -> datetime.timedelta | None:
        return visit.average_duration(self.durations)

    @property
    def average_total(self) -> float | None:
        if not self.totals:
            return None
        return sum(self.totals) / len(self.totals)

    @classmethod
    def compute(
        cls, openings: list[Opening], now: datetime.datetime
    ) -> "OpeningStats":
        """
        Openings ending before they start are wrong data, they would only skew
        the durations and hours.
        """
        valid = [o for o in openings if o.end > o.start]
        hour_counts = [0] * 24
        for o in valid:
            for hour in visit_stats.overlapped_hours(
                o.start.date(), o.start, o.end
            ):
                hour_counts[hour % 24] += 1
        weekday_counts = [0] * 7
        month_counts = [0] * 12
        for o in openings:
            weekday_counts[o.start.weekday()] += 1
            month_counts[o.start.month - 1] += 1
        return cls(
            count=len(openings),
            scope_counts={
                scope: sum(o.scope == scope for o in openings)
                for scope in Opening.Scope
            },
            durations=[o.end - o.start for o in valid],
            totals=[o.entry_total for o in openings if o.start <= now],
            earliest_start=min(
                openings,
                key=lambda o: since_day_start(o, o.start),
                default=None,
            ),
            latest_end=max(
                valid, key=lambda o: since_day_start(o, o.end), default=None
            ),
            hours=[
                Bar(
                    f"{hour:02d}h",
                    f"{hour:02d}h – {(hour + 1) % 24:02d}h",
                    hour_counts[hour],
                )
                for hour in visit_stats.HOURS_FROM_DAY_START
            ],
            weekdays=[
                Bar(name[:3], name, weekday_counts[day])
                for day, name in enumerate(visit_stats.WEEKDAYS)
            ],
            months=[
                Bar(short, name, month_counts[month - 1])
                for month, (short, name) in enumerate(visit_stats.MONTHS, 1)
            ],
        )


def since_day_start(
    opening: Opening, moment: datetime.datetime
) -> datetime.timedelta:
    """
    From the last day start before the opening, so that an opening starting
    at 00:30 counts as late rather than early.
    """
    day_start = opening.start.replace(
        hour=visit_stats.DAY_START_HOUR, minute=0, second=0, microsecond=0
    )
    if day_start > opening.start:
        day_start -= datetime.timedelta(days=1)
    return moment - day_start
