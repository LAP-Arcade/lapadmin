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

    deleted_visits_history: Column[list[HistoryLog]] = relation(
        HistoryLog,
        primaryjoin=lambda: sqlalchemy.and_(
            HistoryLog.matching(Visit, opening_id=Opening.id),
            HistoryLog.action == HistoryLog.Action.DELETE,
        ),
        order_by=HistoryLog.datetime.desc(),
        viewonly=True,
    )
