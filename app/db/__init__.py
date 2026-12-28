import typing as t
from dataclasses import dataclass
from datetime import UTC, date, datetime

import alembic.command
import humps
import sqlalchemy as sa
from alembic.config import Config
from sqlalchemy import MetaData, orm
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped as Column
from sqlalchemy.orm import Session
from sqlalchemy.orm import declarative_mixin as mixin
from sqlalchemy.orm import mapped_column as column

from app import VAR_DIR

URI = f"sqlite:///{VAR_DIR / 'app.db'}"
alembic_cfg = Config("alembic.ini")

try:
    engine = sa.create_engine(URI)
except ModuleNotFoundError as e:
    raise Exception(
        f"{e}"
        "\nPlease install the required dependencies to use the database."
        "\nFor Ubuntu: sudo apt install libsqlite3-dev"
        "\nIf you installed libsqlite after installing Python via pyenv, you"
        " also need to reinstall Python by running `pyenv install` again."
    ) from e


# locks on transaction start rather than only between WRITEs
@sa.event.listens_for(engine, "begin")
def _begin_immediate(connection):
    if connection.get_execution_options().get("immediate"):
        connection.exec_driver_sql("BEGIN IMMEDIATE")


immediate_engine = engine.execution_options(immediate=True)


class Session(Session):
    @dataclass
    class GetOrCreate:
        instance: t.Any
        created: bool

    def greate(self, model, filter=None, defaults=None) -> GetOrCreate:
        """Get or create"""
        instance = self.query(model).filter_by(**filter).first()
        if instance:
            return self.GetOrCreate(instance, False)
        params = {**(filter or {}), **(defaults or {})}
        instance = model(**params)
        self.add(instance)
        return self.GetOrCreate(instance, True)


def session(*, immediate=False, **kwargs) -> Session:
    return Session(bind=immediate_engine if immediate else engine, **kwargs)


def to_json(value):
    if isinstance(value, date):
        return value.isoformat()
    return value


def snapshot(obj) -> dict:
    """
    Converts a SQLAlchemy object to dict, keeping only actual db columns, not
    private attributes or unrelated properties.
    """
    return {
        attr.columns[0].key: to_json(getattr(obj, attr.key))
        for attr in sa.inspect(type(obj)).column_attrs
    }


class Table(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )

    type_annotation_map = {
        dict: sa.JSON(none_as_null=True),
    }

    def __str__(self):
        primary_keys = [c.name for c in self.__table__.columns if c.primary_key]
        return " ".join(f"{key}={getattr(self, key)}" for key in primary_keys)

    def __repr__(self):
        return f"<{self.__class__.__name__} {self}>"

    @orm.declared_attr
    def __tablename__(cls):
        result = humps.decamelize(cls.__name__)
        # Could use https://pypi.org/project/inflect/ but let's see how far we
        # get without it.
        if result[-1] == "s":
            result += "es"
        if result[-1] == "y":
            result = result[:-1] + "ies"
        if result[-1] != "s":
            result += "s"
        return result


def create_all(force=False):
    if not force and sa.inspect(engine).has_table("alembic_version"):
        alembic.command.upgrade(alembic_cfg, "head")
    else:
        Table.metadata.create_all(engine)
        alembic.command.stamp(alembic_cfg, "head")


@mixin
class Id:
    id: Column[int] = column(primary_key=True)


@mixin
class Timed:
    created_at: Column[datetime] = column(default=lambda: datetime.now(UTC))
    updated_at: Column[datetime | None] = column(
        onupdate=lambda: datetime.now(UTC)
    )


from sqlalchemy import ForeignKey  # noqa: E402 F401
from sqlalchemy.orm import relationship as relation  # noqa: E402 F401

from .auth_token import AuthToken  # noqa: E402 F401
from .availability import Availability  # noqa: E402 F401
from .bill import Bill  # noqa: E402 F401
from .history import Historized, HistoryLog  # noqa: E402 F401
from .member import Member  # noqa: E402 F401
from .opening import Opening  # noqa: E402 F401
from .preferred_availability import PreferredAvailability  # noqa: E402 F401
from .visit import Visit  # noqa: E402 F401
