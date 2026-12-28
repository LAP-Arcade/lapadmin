from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from . import Column, ForeignKey, Id, Table, column, relation
from .history import Historized

BILLING_SEGMENT_MINUTES = 30
BILLING_MINIMUM_MINUTES = 10

if TYPE_CHECKING:
    from . import Member, Opening
    from .bill import Bill


class Visit(Table, Id, Historized):
    history_references = ("opening_id",)

    member_id = column(ForeignKey("members.id"), nullable=True)
    opening_id = column(ForeignKey("openings.id"))
    invited_by_id = column(ForeignKey("members.id"), nullable=True)

    member: Column[Member | None] = relation(
        "Member", foreign_keys=[member_id], back_populates="visits"
    )
    invited_by: Column[Member | None] = relation(
        "Member", foreign_keys=[invited_by_id], back_populates="invitees"
    )
    opening: Column[Opening] = relation("Opening", back_populates="visits")
    bills: Column[list[Bill]] = relation(
        "Bill",
        secondary="bill_visits",
        back_populates="visits",
    )

    entry: Column[datetime.datetime] = column(nullable=True)
    exit: Column[datetime.datetime] = column(nullable=True)
    paid: Column[bool] = column(default=False, nullable=False)
    billed_amount: Column[float] = column(nullable=True)
    note: Column[str] = column(nullable=True)
    is_staffing: Column[bool] = column(default=False)

    @property
    def display_name(self) -> str:
        if self.invited_by:
            return f"+1 de {self.invited_by}"
        return str(self.member)

    @property
    def sort_key(self) -> str:
        """Groups +1s right after the visit of who invited them"""
        return str(self.member or self.invited_by).lower()

    @property
    def computed_price(self) -> float | None:
        if self.billed_duration is None:
            return None
        return (
            self.billed_duration.total_seconds()
            / 3600
            * self.opening.price_per_hour
        )

    @property
    def effective_price(self) -> float | None:
        if self.billed_amount is not None:
            return self.billed_amount
        return self.computed_price

    @property
    def finished(self) -> bool:
        return self.exit is not None

    @property
    def duration(self) -> datetime.timedelta:
        return self.exit - self.entry

    @property
    def billed_duration(self) -> datetime.timedelta | None:
        if not self.entry or not self.exit:
            return None
        total_minutes = self.duration.total_seconds() / 60
        if total_minutes < 0:
            return None
        if free_after_hours := self.opening.free_after_hours:
            total_minutes = min(total_minutes, free_after_hours * 60)
        full_segments = int(total_minutes // BILLING_SEGMENT_MINUTES)
        remainder = total_minutes % BILLING_SEGMENT_MINUTES
        if full_segments == 0:
            billed_segments = 1
        elif remainder > BILLING_MINIMUM_MINUTES:
            billed_segments = full_segments + 1
        else:
            billed_segments = full_segments
        return datetime.timedelta(
            minutes=billed_segments * BILLING_SEGMENT_MINUTES
        )


def stay_durations(visits: list[Visit]) -> list[datetime.timedelta]:
    return [
        visit.duration
        for visit in visits
        if visit.entry and visit.exit and visit.exit >= visit.entry
    ]


def average_duration(
    durations: list[datetime.timedelta],
) -> datetime.timedelta | None:
    if not durations:
        return None
    return sum(durations, datetime.timedelta()) / len(durations)
