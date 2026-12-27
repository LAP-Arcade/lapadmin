from __future__ import annotations

from datetime import datetime, UTC
from enum import StrEnum, auto
from typing import TYPE_CHECKING, Any

import sqlalchemy.orm

from . import Column, ForeignKey, Id, Table, column, mixin, relation, to_json

if TYPE_CHECKING:
    from .staff import Staff


class HistoryLog(Table, Id):
    class EntityType(StrEnum):
        VISITOR = auto()
        OPENING = auto()
        VISIT = auto()
        BILL_ATTACHMENT = auto()
        STAFF = auto()
        AVAILABILITY = auto()

    class Action(StrEnum):
        CREATE = auto()
        UPDATE = auto()
        DELETE = auto()

    reference_id: Column[int | None]
    reference_extra: Column[dict | None]
    author_id = column(ForeignKey("staff.id"), nullable=True)
    author: Column[Staff | None] = relation("Staff")
    datetime: Column[datetime] = column(default=lambda: datetime.now(UTC))
    type: Column[EntityType]
    before: Column[dict | None]
    after: Column[dict | None]

    @property
    def action(self) -> Action:
        if self.before is None:
            return self.Action.CREATE
        if self.after is None:
            return self.Action.DELETE
        return self.Action.UPDATE

    @classmethod
    def entity_type_of(cls, subject) -> EntityType:
        if isinstance(subject, str):
            return cls.EntityType(subject)
        type_ = subject if isinstance(subject, type) else type(subject)
        return cls.EntityType(type_.__name__.lower())

    @staticmethod
    def references_by_id(type_) -> bool:
        primary_keys = type_.__table__.primary_key.columns
        return (
            len(primary_keys) == 1
            and primary_keys[0].name == "id"
            and primary_keys[0].type.python_type is int
        )

    @classmethod
    def reference_of(cls, subject) -> tuple[int | None, dict | None]:
        if isinstance(subject, (str, type)):
            return None, None
        if cls.references_by_id(type(subject)):
            return subject.id, None
        return None, {
            column.key: to_json(getattr(subject, column.key))
            for column in subject.__table__.primary_key.columns
        }

    @property
    def changes(self) -> list[tuple[str, Any, Any]]:
        before = self.before or {}
        after = self.after or {}
        keys = dict.fromkeys([*before, *after])
        return [(key, before.get(key), after.get(key)) for key in keys]


def json_value_as(element, column: sqlalchemy.Column):
    python_type = column.type.python_type
    if python_type is bool:
        return element.as_boolean()
    if python_type is int:
        return element.as_integer()
    if python_type is float:
        return element.as_float()
    return element.as_string()


@mixin
class Historized:
    @classmethod
    def history_join(cls):
        if HistoryLog.references_by_id(cls):
            reference_match = [
                sqlalchemy.orm.foreign(HistoryLog.reference_id) == cls.id
            ]
        else:
            reference_match = [
                sqlalchemy.orm.foreign(
                    json_value_as(
                        HistoryLog.reference_extra[column.key], column
                    )
                )
                == column
                for column in cls.__table__.primary_key.columns
            ]
        return sqlalchemy.and_(
            HistoryLog.type == HistoryLog.entity_type_of(cls), *reference_match
        )

    @sqlalchemy.orm.declared_attr
    def history(cls) -> Column[list[HistoryLog]]:
        return relation(
            HistoryLog,
            primaryjoin=cls.history_join,
            order_by=HistoryLog.datetime.desc(),
            viewonly=True,
        )
