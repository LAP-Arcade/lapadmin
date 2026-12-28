import datetime
import enum
from enum import StrEnum
from typing import TYPE_CHECKING

from . import Column, ForeignKey, Table, column, relation
from .history import Historized

if TYPE_CHECKING:
    from .member import Member


class Availability(Table, Historized):
    class Type(StrEnum):
        OPENING = enum.auto()
        CLOSING = enum.auto()
        ALL_DAY = enum.auto()

    member_id = column(ForeignKey("members.id"), primary_key=True)
    date: Column[datetime.date] = column(primary_key=True)
    type: Column[Type]

    member: Column["Member"] = relation(
        "Member", back_populates="availabilities"
    )

    def __str__(self):
        return f"{self.member}: {self.type}"
