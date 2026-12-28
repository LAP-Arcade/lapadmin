import secrets
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from . import Column, ForeignKey, Id, Table, column, relation

if TYPE_CHECKING:
    from .member import Member


class AuthToken(Table, Id):
    member_id = column(ForeignKey("members.id"))
    token: Column[str] = column(nullable=False)
    created: Column[datetime] = column(default=lambda: datetime.now(UTC))

    member: Column["Member"] = relation("Member", back_populates="tokens")

    def __init__(self, member):
        if isinstance(member, int):
            self.member_id = member
        else:
            self.member_id = member.id
        self.token = secrets.token_hex(32)

    @property
    def is_valid(self) -> bool:
        created = self.created.replace(tzinfo=UTC)
        return created > datetime.now(UTC) - timedelta(days=30)

    @property
    def cookie(self) -> str:
        return f"{self.id}-{self.token}"

    @classmethod
    def validate(cls, session, token: str) -> "AuthToken | None":
        parts = token.split("-", 1)
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1]:
            return None
        id, token = parts
        entry = session.query(cls).filter_by(id=id).first()
        if (
            entry
            and secrets.compare_digest(entry.token, token)
            and entry.is_valid
        ):
            return entry
        return None

    @classmethod
    def delete_expired(cls, session) -> int:
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)
        return (
            session.query(cls)
            .filter(cls.created < cutoff)
            .delete(synchronize_session=False)
        )
