import dataclasses
import datetime
import math

from app.db import Member, Visit, visit

WEEKDAYS = [
    "Lundi",
    "Mardi",
    "Mercredi",
    "Jeudi",
    "Vendredi",
    "Samedi",
    "Dimanche",
]
MONTHS = [
    ("Jan", "Janvier"),
    ("Fév", "Février"),
    ("Mars", "Mars"),
    ("Avr", "Avril"),
    ("Mai", "Mai"),
    ("Juin", "Juin"),
    ("Juil", "Juillet"),
    ("Août", "Août"),
    ("Sep", "Septembre"),
    ("Oct", "Octobre"),
    ("Nov", "Novembre"),
    ("Déc", "Décembre"),
]

DAY_START_HOUR = 9
HOURS_FROM_DAY_START = [(DAY_START_HOUR + i) % 24 for i in range(24)]

KINDS = {"staffing": "Staffings", "visit": "Visites"}


def kind_of(v: Visit) -> str:
    return "staffing" if v.is_staffing else "visit"


def available_kinds(member: Member, visits: list[Visit]) -> set[str]:
    """Former staff keep their staffings, so those still count."""
    if member.is_staff or any(v.is_staffing for v in visits):
        return set(KINDS)
    return {"visit"}


def of_kinds(visits: list[Visit], kinds: set[str]) -> list[Visit]:
    return [v for v in visits if kind_of(v) in kinds]


WEEKDAY_OPTIONS = list(enumerate(WEEKDAYS))
MONTH_OPTIONS = [(month, name) for month, (_, name) in enumerate(MONTHS, 1)]


@dataclasses.dataclass
class Bar:
    short_label: str
    label: str
    count: int
    disabled: bool = False


@dataclasses.dataclass
class VisitStats:
    staffing_count: int
    visit_count: int
    stays: list[datetime.timedelta]
    hours: list[Bar]
    weekdays: list[Bar]
    months: list[Bar]

    @property
    def average_stay(self) -> datetime.timedelta | None:
        return visit.average_duration(self.stays)

    @classmethod
    def compute(
        cls,
        visits: list[Visit],
        weekdays: set[int] | None = None,
        months: set[int] | None = None,
    ) -> "VisitStats":
        """
        Only the visits on the given weekdays (0 is Monday) and months (1 is
        January) count. The weekday and month bars ignore their own filter and
        disable the other bars instead, to compare them.
        """

        def on_weekdays(v: Visit) -> bool:
            return not weekdays or v.opening.start.weekday() in weekdays

        def in_months(v: Visit) -> bool:
            return not months or v.opening.start.month in months

        weekday_counts = [0] * 7
        month_counts = [0] * 12
        for v in visits:
            if in_months(v):
                weekday_counts[v.opening.start.weekday()] += 1
            if on_weekdays(v):
                month_counts[v.opening.start.month - 1] += 1
        visits = [v for v in visits if on_weekdays(v) and in_months(v)]
        hour_counts = [0] * 24
        for v in visits:
            for hour in present_hours(v):
                hour_counts[hour % 24] += 1
        return cls(
            staffing_count=sum(v.is_staffing for v in visits),
            visit_count=sum(not v.is_staffing for v in visits),
            stays=visit.stay_durations(visits),
            hours=[
                Bar(
                    f"{hour:02d}h",
                    f"{hour:02d}h – {(hour + 1) % 24:02d}h",
                    hour_counts[hour],
                )
                for hour in HOURS_FROM_DAY_START
            ],
            weekdays=[
                Bar(
                    name[:3],
                    name,
                    weekday_counts[day],
                    disabled=bool(weekdays) and day not in weekdays,
                )
                for day, name in enumerate(WEEKDAYS)
            ],
            months=[
                Bar(
                    short,
                    name,
                    month_counts[month - 1],
                    disabled=bool(months) and month not in months,
                )
                for month, (short, name) in enumerate(MONTHS, start=1)
            ],
        )


def present_hours(v: Visit) -> range:
    """
    Every hour slot the stay overlaps, or only the entry hour when the exit is
    missing.
    """
    if not v.entry:
        return range(0)
    if not v.exit or v.exit <= v.entry:
        first = overlapped_hours(v.opening.start.date(), v.entry, v.entry)
        return range(first.start, first.start + 1)
    return overlapped_hours(v.opening.start.date(), v.entry, v.exit)


def overlapped_hours(
    day: datetime.date, start: datetime.datetime, end: datetime.datetime
) -> range:
    """
    Hours counted from midnight of the day, so 25 is 1am the next day, and an
    hour slot counts as soon as it is overlapped.
    """
    midnight = datetime.datetime.combine(day, datetime.time())
    first = int((start - midnight).total_seconds() // 3600)
    last = math.ceil((end - midnight).total_seconds() / 3600)
    return range(first, last)
