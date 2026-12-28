import datetime
import enum
from enum import StrEnum
import flask
import sqlalchemy
import sqlalchemy.orm

from . import Column, Id, Table, column, relation
from .history import Historized, HistoryLog
from .visit import Visit


class Opening(Table, Id, Historized):
    history_references = ("start",)

    class Scope(StrEnum):
        PUBLIC = enum.auto()
        PRIVATE = enum.auto()

        def __str__(self):
            return self.name.upper()

        @property
        def label(self) -> str:
            return {
                Opening.Scope.PUBLIC: "Publique",
                Opening.Scope.PRIVATE: "Privée",
            }[self]

    start: Column[datetime.datetime]
    end: Column[datetime.datetime]
    scope: Column[Scope] = column(default=Scope.PUBLIC)
    note: Column[str | None]
    price_per_hour: Column[float] = column(
        default=lambda: flask.current_app.config["DEFAULT_PRICE_PER_HOUR"]
    )
    # 0 means every hour is paid
    free_after_hours: Column[float] = column(
        default=lambda: flask.current_app.config["ENTRY_FREE_AFTER_X_HOURS"]
    )

    def __str__(self):
        hour_start = self.start.strftime("%H:%M")
        hour_end = self.end.strftime("%H:%M")
        return f"#{self.id} {self.month}-{self.day} {hour_start} - {hour_end}"

    @property
    def month(self):
        return self.start.strftime("%Y-%m")

    @property
    def day(self):
        return self.start.strftime("%d")

    visits: Column[list["Visit"]] = relation("Visit", back_populates="opening")

    @property
    def entry_total(self) -> float:
        return sum(
            visit.effective_price or 0
            for visit in self.visits
            if not visit.is_staffing
        )

    @property
    def stay_durations(self) -> list[datetime.timedelta]:
        return [
            visit.duration
            for visit in self.visits
            if not visit.is_staffing
            and visit.entry
            and visit.exit
            and visit.exit >= visit.entry
        ]

    @property
    def average_stay(self) -> datetime.timedelta | None:
        if durations := self.stay_durations:
            return sum(durations, datetime.timedelta()) / len(durations)
        return None

    @property
    def peak_visitors(self) -> int:
        """Visitors without an exit time count as still present."""
        changes = []
        for visit in self.visits:
            if visit.is_staffing or not visit.entry:
                continue
            changes.append((visit.entry, 1))
            if visit.exit:
                changes.append((visit.exit, -1))
        # At the same minute, the -1 sorts first so someone leaving isn't
        # counted alongside someone arriving
        present = peak = 0
        for _, change in sorted(changes):
            present += change
            peak = max(peak, present)
        return peak

    deleted_visits_history: Column[list[HistoryLog]] = relation(
        HistoryLog,
        primaryjoin=lambda: sqlalchemy.and_(
            HistoryLog.matching(Visit, opening_id=Opening.id),
            HistoryLog.action == HistoryLog.Action.DELETE,
        ),
        order_by=HistoryLog.datetime.desc(),
        viewonly=True,
    )
