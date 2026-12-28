"""Autoincrement ids of historized tables

Revision ID: 4df44eef03d8
Revises: 2d9c5814e6bb
Create Date: 2026-12-28 13:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4df44eef03d8"
down_revision: Union[str, None] = "2d9c5814e6bb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("members", "openings", "visits")


def set_autoincrement(enabled: bool):
    # SQLite can only add AUTOINCREMENT by rebuilding the table
    for table in TABLES:
        with op.batch_alter_table(
            table,
            recreate="always",
            table_kwargs={"sqlite_autoincrement": enabled},
        ):
            pass


def upgrade() -> None:
    set_autoincrement(True)


def downgrade() -> None:
    set_autoincrement(False)
