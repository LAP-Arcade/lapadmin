"""Rename visitors to members, and make staff accounts members

Staff used to be a separate table filled from data/staff.yml. Each staff
account is now a member with is_staff and discord_id set, so everything that
pointed to staff.id (availabilities, auth tokens, history authors) is moved to
the matching member. Staffing an opening becomes a visit with is_staffing.

Revision ID: 52c2231881d8
Revises: 033cbcc194e3
Create Date: 2026-12-27 23:00:00.000000

"""

import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "52c2231881d8"
down_revision: Union[str, None] = "033cbcc194e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Staff accounts whose name isn't the nick of their member
STAFF_MEMBER_NICKS = {"Adam": "Adam (le vrai)"}
# Kept in data/staff.yml for another feature, it isn't a member
STAFF_WITHOUT_MEMBER = {"Mottie"}

AVAILABILITY_TYPE = sa.Enum("OPENING", "CLOSING", "ALL_DAY", name="type")


def entity_type(*names):
    return sa.Enum(
        *names,
        "OPENING",
        "VISIT",
        "BILL_ATTACHMENT",
        "AVAILABILITY",
        name="entitytype",
    )


def rebuild(table, columns, *elements, select):
    """
    SQLite can't alter primary keys or foreign keys in place, so the table is
    created again under a temporary name and filled with `select`.
    """
    new_table = f"_new_{table}"
    op.create_table(new_table, *elements)
    op.execute(f"INSERT INTO {new_table} ({', '.join(columns)}) {select}")
    op.drop_table(table)
    op.rename_table(new_table, table)


def find_member_id(members, nick):
    exact = [id for id, member_nick in members if member_nick == nick]
    if len(exact) == 1:
        return exact[0]
    folded = [
        id
        for id, member_nick in members
        if member_nick and member_nick.casefold() == nick.casefold()
    ]
    if len(folded) == 1:
        return folded[0]
    return None


def rename_history_keys(old, new):
    connection = op.get_bind()
    rows = connection.execute(
        sa.text('SELECT id, "before", "after" FROM history_logs')
    ).all()
    for id, *snapshots in rows:
        renamed = []
        for snapshot in snapshots:
            data = json.loads(snapshot) if snapshot else None
            if isinstance(data, dict) and old in data:
                data[new] = data.pop(old)
            renamed.append(json.dumps(data) if data is not None else None)
        if renamed != list(snapshots):
            connection.execute(
                sa.text(
                    'UPDATE history_logs SET "before" = :before,'
                    ' "after" = :after WHERE id = :id'
                ),
                {"id": id, "before": renamed[0], "after": renamed[1]},
            )


def upgrade() -> None:
    connection = op.get_bind()

    member_columns = [
        "email",
        "id",
        "first_name",
        "last_name",
        "nick",
        "member_since",
        "deleted_at",
        "self_edit_uuid",
    ]
    op.create_table(
        "members",
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("first_name", sa.String(), nullable=True),
        sa.Column("last_name", sa.String(), nullable=True),
        sa.Column("nick", sa.String(), nullable=True),
        sa.Column("member_since", sa.Date(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("self_edit_uuid", sa.String(), nullable=True),
        sa.Column(
            "is_staff", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("discord_id", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_members")),
        sa.UniqueConstraint("discord_id", name=op.f("uq_members_discord_id")),
    )
    op.execute(
        f"INSERT INTO members ({', '.join(member_columns)})"
        f" SELECT {', '.join(member_columns)} FROM visitors"
    )
    op.drop_table("visitors")

    members = connection.execute(
        sa.text("SELECT id, nick FROM members WHERE deleted_at IS NULL")
    ).all()
    staff = connection.execute(
        sa.text("SELECT id, name, discord_id FROM staff")
    ).all()
    op.create_table(
        "_staff_members",
        sa.Column("staff_id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), nullable=False, unique=True),
    )
    for staff_id, name, discord_id in staff:
        if name in STAFF_WITHOUT_MEMBER:
            continue
        member_id = find_member_id(members, STAFF_MEMBER_NICKS.get(name, name))
        if member_id is None:
            member_id = connection.execute(
                sa.text("INSERT INTO members (nick) VALUES (:nick)"),
                {"nick": name},
            ).lastrowid
        connection.execute(
            sa.text(
                "UPDATE members SET is_staff = 1, discord_id = :discord_id"
                " WHERE id = :id"
            ),
            {"id": member_id, "discord_id": discord_id},
        )
        connection.execute(
            sa.text(
                "INSERT INTO _staff_members VALUES (:staff_id, :member_id)"
            ),
            {"staff_id": staff_id, "member_id": member_id},
        )

    visit_columns = [
        "member_id",
        "opening_id",
        "entry",
        "exit",
        "paid",
        "billed_amount",
        "note",
        "id",
        "invited_by_id",
        "is_staffing",
    ]
    rebuild(
        "visits",
        visit_columns,
        sa.Column("member_id", sa.Integer(), nullable=True),
        sa.Column("opening_id", sa.Integer(), nullable=True),
        sa.Column("entry", sa.DateTime(), nullable=True),
        sa.Column("exit", sa.DateTime(), nullable=True),
        sa.Column(
            "paid", sa.Boolean(), nullable=False, server_default=sa.text("'0'")
        ),
        sa.Column("billed_amount", sa.Double(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invited_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "is_staffing",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_visits")),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["members.id"],
            name=op.f("fk_visits_member_id_members"),
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_id"],
            ["members.id"],
            name=op.f("fk_visits_invited_by_id_members"),
        ),
        sa.ForeignKeyConstraint(
            ["opening_id"],
            ["openings.id"],
            name=op.f("fk_visits_opening_id_openings"),
        ),
        select="SELECT visitor_id, opening_id, entry, exit, paid,"
        " billed_amount, note, id, invited_by_id, 0 FROM visits",
    )

    rebuild(
        "availabilities",
        ["member_id", "date", "type"],
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("type", AVAILABILITY_TYPE, nullable=False),
        sa.PrimaryKeyConstraint(
            "member_id", "date", name=op.f("pk_availabilities")
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["members.id"],
            name=op.f("fk_availabilities_member_id_members"),
        ),
        select="SELECT m.member_id, a.date, a.type FROM availabilities a"
        " JOIN _staff_members m ON m.staff_id = a.staff_id",
    )

    rebuild(
        "preferred_availabilities",
        ["member_id", "weekday", "type"],
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("type", AVAILABILITY_TYPE, nullable=False),
        sa.PrimaryKeyConstraint(
            "member_id", "weekday", name=op.f("pk_preferred_availabilities")
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["members.id"],
            name=op.f("fk_preferred_availabilities_member_id_members"),
        ),
        select="SELECT m.member_id, p.weekday, p.type"
        " FROM preferred_availabilities p"
        " JOIN _staff_members m ON m.staff_id = p.staff_id",
    )

    rebuild(
        "auth_tokens",
        ["member_id", "token", "created", "id"],
        sa.Column("member_id", sa.Integer(), nullable=True),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("created", sa.DateTime(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_tokens")),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["members.id"],
            name=op.f("fk_auth_tokens_member_id_members"),
        ),
        select="SELECT m.member_id, t.token, t.created, t.id FROM auth_tokens t"
        " JOIN _staff_members m ON m.staff_id = t.staff_id",
    )

    history_columns = [
        "author_id",
        "reference_id",
        "reference_extra",
        "datetime",
        "type",
        '"before"',
        '"after"',
        "id",
    ]
    rebuild(
        "history_logs",
        history_columns,
        sa.Column("author_id", sa.Integer(), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("reference_extra", sa.JSON(), nullable=True),
        sa.Column("datetime", sa.DateTime(), nullable=False),
        sa.Column("type", entity_type("MEMBER"), nullable=False),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_history_logs")),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["members.id"],
            name=op.f("fk_history_logs_author_id_members"),
        ),
        select="SELECT m.member_id, h.reference_id, h.reference_extra,"
        " h.datetime,"
        " CASE h.type WHEN 'VISITOR' THEN 'MEMBER' ELSE h.type END,"
        ' h."before", h."after", h.id FROM history_logs h'
        " LEFT JOIN _staff_members m ON m.staff_id = h.author_id"
        " WHERE h.type != 'STAFF'",
    )
    rename_history_keys("visitor_id", "member_id")

    op.drop_table("_staff_members")
    op.drop_table("staff")
    op.drop_table("staffings")


def downgrade() -> None:
    """
    Staff accounts are recreated with the id of their member, so staff ids
    don't need any mapping. Staffing visits become regular visits.
    """
    op.create_table(
        "staff",
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("discord_id", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff")),
        sa.UniqueConstraint("discord_id", name=op.f("uq_staff_discord_id")),
    )
    op.execute(
        "INSERT INTO staff (name, discord_id, id)"
        " SELECT COALESCE(nick, first_name, 'Membre #' || id),"
        " COALESCE(discord_id, 'missing-' || id), id"
        " FROM members WHERE is_staff"
    )
    op.create_table(
        "staffings",
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("opening_id", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staffings")),
    )

    rename_history_keys("member_id", "visitor_id")
    rebuild(
        "history_logs",
        [
            "author_id",
            "reference_id",
            "reference_extra",
            "datetime",
            "type",
            '"before"',
            '"after"',
            "id",
        ],
        sa.Column("author_id", sa.Integer(), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("reference_extra", sa.JSON(), nullable=True),
        sa.Column("datetime", sa.DateTime(), nullable=False),
        sa.Column("type", entity_type("VISITOR", "STAFF"), nullable=False),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_history_logs")),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["staff.id"],
            name=op.f("fk_history_logs_author_id_staff"),
        ),
        select="SELECT s.id, h.reference_id, h.reference_extra, h.datetime,"
        " CASE h.type WHEN 'MEMBER' THEN 'VISITOR' ELSE h.type END,"
        ' h."before", h."after", h.id FROM history_logs h'
        " LEFT JOIN staff s ON s.id = h.author_id",
    )

    rebuild(
        "auth_tokens",
        ["staff_id", "token", "created", "id"],
        sa.Column("staff_id", sa.Integer(), nullable=True),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("created", sa.DateTime(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_tokens")),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_auth_tokens_staff_id_staff"),
        ),
        select="SELECT t.member_id, t.token, t.created, t.id FROM auth_tokens t"
        " JOIN staff s ON s.id = t.member_id",
    )

    rebuild(
        "preferred_availabilities",
        ["staff_id", "weekday", "type"],
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("type", AVAILABILITY_TYPE, nullable=False),
        sa.PrimaryKeyConstraint(
            "staff_id", "weekday", name=op.f("pk_preferred_availabilities")
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_preferred_availabilities_staff_id_staff"),
        ),
        select="SELECT p.member_id, p.weekday, p.type"
        " FROM preferred_availabilities p"
        " JOIN staff s ON s.id = p.member_id",
    )

    rebuild(
        "availabilities",
        ["staff_id", "date", "type"],
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("type", AVAILABILITY_TYPE, nullable=False),
        sa.PrimaryKeyConstraint(
            "staff_id", "date", name=op.f("pk_availabilities")
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_availabilities_staff_id_staff"),
        ),
        select="SELECT a.member_id, a.date, a.type FROM availabilities a"
        " JOIN staff s ON s.id = a.member_id",
    )

    rebuild(
        "visits",
        [
            "visitor_id",
            "opening_id",
            "entry",
            "exit",
            "paid",
            "billed_amount",
            "note",
            "id",
            "invited_by_id",
        ],
        sa.Column("visitor_id", sa.Integer(), nullable=True),
        sa.Column("opening_id", sa.Integer(), nullable=True),
        sa.Column("entry", sa.DateTime(), nullable=True),
        sa.Column("exit", sa.DateTime(), nullable=True),
        sa.Column(
            "paid", sa.Boolean(), nullable=False, server_default=sa.text("'0'")
        ),
        sa.Column("billed_amount", sa.Double(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invited_by_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_visits")),
        sa.ForeignKeyConstraint(
            ["visitor_id"],
            ["visitors.id"],
            name=op.f("fk_visits_visitor_id_visitors"),
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_id"],
            ["visitors.id"],
            name=op.f("fk_visits_invited_by_id_visitors"),
        ),
        sa.ForeignKeyConstraint(
            ["opening_id"],
            ["openings.id"],
            name=op.f("fk_visits_opening_id_openings"),
        ),
        select="SELECT member_id, opening_id, entry, exit, paid,"
        " billed_amount, note, id, invited_by_id FROM visits",
    )

    member_columns = [
        "email",
        "id",
        "first_name",
        "last_name",
        "nick",
        "member_since",
        "deleted_at",
        "self_edit_uuid",
    ]
    rebuild(
        "members",
        member_columns,
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("first_name", sa.String(), nullable=True),
        sa.Column("last_name", sa.String(), nullable=True),
        sa.Column("nick", sa.String(), nullable=True),
        sa.Column("member_since", sa.Date(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("self_edit_uuid", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_visitors")),
        select=f"SELECT {', '.join(member_columns)} FROM members",
    )
    op.rename_table("members", "visitors")
