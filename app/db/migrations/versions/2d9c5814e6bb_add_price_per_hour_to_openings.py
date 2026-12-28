"""add price per hour and free after hours to openings

Revision ID: 2d9c5814e6bb
Revises: 40059674d63d
Create Date: 2026-12-28 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2d9c5814e6bb"
down_revision: Union[str, None] = "40059674d63d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The values that were hardcoded before they became configurable per
    # opening: 3€ per hour, free after 4 hours
    with op.batch_alter_table("openings", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "price_per_hour",
                sa.Double(),
                nullable=False,
                server_default="3",
            )
        )
        batch_op.add_column(
            sa.Column(
                "free_after_hours",
                sa.Double(),
                nullable=False,
                server_default="4",
            )
        )
    with op.batch_alter_table("openings", schema=None) as batch_op:
        batch_op.alter_column("price_per_hour", server_default=None)
        batch_op.alter_column("free_after_hours", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("openings", schema=None) as batch_op:
        batch_op.drop_column("free_after_hours")
        batch_op.drop_column("price_per_hour")
