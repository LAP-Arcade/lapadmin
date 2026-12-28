from datetime import datetime

from app.db.member import Member


def test_given_no_deleted_at_when_checking_is_deleted_then_returns_false():
    assert Member(deleted_at=None).is_deleted is False


def test_given_a_deleted_at_when_checking_is_deleted_then_returns_true():
    assert Member(deleted_at=datetime(2026, 1, 1, 12, 0)).is_deleted is True


def test_given_a_deleted_member_with_missing_fields_when_checking_is_incomplete_then_returns_false():
    member = Member()
    member.first_name = ""
    member.last_name = ""
    member.email = ""
    member.deleted_at = datetime(2026, 1, 1, 12, 0)
    assert member.is_incomplete is False
