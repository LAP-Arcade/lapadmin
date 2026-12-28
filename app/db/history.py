from __future__ import annotations

from datetime import datetime, UTC
from enum import StrEnum, auto
from typing import TYPE_CHECKING, Any

import sqlalchemy.orm
from sqlalchemy.ext.hybrid import hybrid_property

from . import Column, ForeignKey, Id, Table, column, mixin, relation, to_json

if TYPE_CHECKING:
    from .member import Member


class HistoryLog(Table, Id):
    class EntityType(StrEnum):
        MEMBER = auto()
        OPENING = auto()
        VISIT = auto()
        BILL_ATTACHMENT = auto()
        AVAILABILITY = auto()

        @property
        def label(self) -> str:
            return {
                HistoryLog.EntityType.MEMBER: "Membre",
                HistoryLog.EntityType.OPENING: "Ouverture",
                HistoryLog.EntityType.VISIT: "Visite",
                HistoryLog.EntityType.BILL_ATTACHMENT: "Facture",
                HistoryLog.EntityType.AVAILABILITY: "Disponibilité",
            }[self]

    class Action(StrEnum):
        CREATE = auto()
        UPDATE = auto()
        DELETE = auto()

        @property
        def label(self) -> str:
            return {
                HistoryLog.Action.CREATE: "Création",
                HistoryLog.Action.UPDATE: "Modification",
                HistoryLog.Action.DELETE: "Suppression",
            }[self]

    reference_id: Column[int | None]
    reference_extra: Column[dict | None]
    author_id = column(ForeignKey("members.id"), nullable=True)
    author: Column[Member | None] = relation("Member")
    datetime: Column[datetime] = column(default=lambda: datetime.now(UTC))
    type: Column[EntityType]
    before: Column[dict | None]
    after: Column[dict | None]

    subject_history: Column[list[HistoryLog]] = relation(
        "HistoryLog",
        primaryjoin=lambda: sqlalchemy.and_(
            sqlalchemy.orm.foreign(sqlalchemy.orm.remote(HistoryLog.type))
            == HistoryLog.type,
            sqlalchemy.orm.foreign(
                sqlalchemy.orm.remote(HistoryLog.reference_id)
            )
            == HistoryLog.reference_id,
        ),
        order_by=lambda: HistoryLog.datetime.desc(),
        viewonly=True,
    )

    @hybrid_property
    def action(self) -> Action:
        if self.before is None:
            return self.Action.CREATE
        if self.after is None:
            return self.Action.DELETE
        return self.Action.UPDATE

    @action.expression
    def action(cls):
        return sqlalchemy.case(
            (cls.before.is_(None), cls.Action.CREATE.value),
            (cls.after.is_(None), cls.Action.DELETE.value),
            else_=cls.Action.UPDATE.value,
        )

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
        keys = list(getattr(subject, "history_references", ()))
        if cls.references_by_id(type(subject)):
            reference_id = subject.id
        else:
            reference_id = None
            keys += [
                column.key for column in subject.__table__.primary_key.columns
            ]
        extra = {key: to_json(getattr(subject, key)) for key in keys}
        return reference_id, extra or None

    @classmethod
    def matching(cls, subject_type, id=None, **extra):
        """
        Values can also be columns, to use it as a relationship's join
        condition.
        """
        conditions = [cls.type == cls.entity_type_of(subject_type)]
        if id is not None:
            conditions.append(sqlalchemy.orm.foreign(cls.reference_id) == id)
        for key, value in extra.items():
            column = subject_type.__table__.columns[key]
            extracted = json_value_as(cls.reference_extra[key], column)
            conditions.append(
                sqlalchemy.orm.foreign(extracted) == to_json(value)
            )
        return sqlalchemy.and_(*conditions)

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
    # Without it SQLite reuses the id of the latest deleted row, and the new
    # row would inherit its history
    __table_args__ = {"sqlite_autoincrement": True}

    # Columns copied to each entry's reference_extra to find it from them, like
    # the history of all the visits of an opening
    history_references: tuple[str, ...] = ()

    @classmethod
    def history_join(cls):
        if HistoryLog.references_by_id(cls):
            return HistoryLog.matching(cls, id=cls.id)
        primary_keys = cls.__table__.primary_key.columns
        return HistoryLog.matching(
            cls, **{column.key: column for column in primary_keys}
        )

    @sqlalchemy.orm.declared_attr
    def history(cls) -> Column[list[HistoryLog]]:
        return relation(
            HistoryLog,
            primaryjoin=cls.history_join,
            order_by=HistoryLog.datetime.desc(),
            viewonly=True,
        )
