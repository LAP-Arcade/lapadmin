import datetime

import flask
import sqlalchemy.orm
from arrow import Arrow

from app import app, pager, private
from app.db import HistoryLog, Member, Opening

SYSTEM_AUTHOR = "system"
TYPES = list(HistoryLog.EntityType)
ACTIONS = list(HistoryLog.Action)


@private.get("/log/")
def log():
    args = flask.request.args
    with app.session() as s:
        query = (
            s.query(HistoryLog)
            .options(sqlalchemy.orm.selectinload(HistoryLog.author))
            .order_by(HistoryLog.datetime.desc(), HistoryLog.id.desc())
        )
        if types := [t for t in args.getlist("type") if t in TYPES]:
            query = query.filter(HistoryLog.type.in_(types))
        if actions := [a for a in args.getlist("action") if a in ACTIONS]:
            query = query.filter(HistoryLog.action.in_(actions))
        selected_authors = args.getlist("author")
        author_ids = [int(a) for a in selected_authors if a.isdigit()]
        conditions = []
        if author_ids:
            conditions.append(HistoryLog.author_id.in_(author_ids))
        if SYSTEM_AUTHOR in selected_authors:
            conditions.append(HistoryLog.author_id.is_(None))
        if conditions:
            query = query.filter(sqlalchemy.or_(*conditions))
        if after := args.get("after", type=datetime.date.fromisoformat):
            query = query.filter(HistoryLog.datetime >= utc_start_of(after))
        if before := args.get("before", type=datetime.date.fromisoformat):
            day_after = before + datetime.timedelta(days=1)
            query = query.filter(HistoryLog.datetime < utc_start_of(day_after))

        logs_page = pager.paginate(query)
        subjects = describe_subjects(s, logs_page.items)
        authors = sorted(
            s.query(Member)
            .join(HistoryLog, HistoryLog.author_id == Member.id)
            .distinct()
        )

    return app.render(
        "log",
        logs_page=logs_page,
        subjects=subjects,
        authors=authors,
        system_author=SYSTEM_AUTHOR,
        HistoryLog=HistoryLog,
    )


def utc_start_of(day: datetime.date) -> datetime.datetime:
    """History dates are stored in naive UTC."""
    return Arrow.fromdate(day, tzinfo="Europe/Paris").to("UTC").naive


def describe_subjects(session, logs) -> dict[int, tuple[str, str | None]]:
    """A label and a link to the subject of each entry, by entry id."""
    opening_ids = set()
    member_ids = set()
    for log in logs:
        extra = log.reference_extra or {}
        if log.type == HistoryLog.EntityType.OPENING:
            opening_ids.add(log.reference_id)
        elif log.type == HistoryLog.EntityType.VISIT:
            opening_ids.add(extra.get("opening_id"))
        elif log.type == HistoryLog.EntityType.MEMBER:
            member_ids.add(log.reference_id)
        elif log.type == HistoryLog.EntityType.AVAILABILITY:
            member_ids.add(extra.get("member_id"))
    opening_starts = dict(
        session.query(Opening.id, Opening.start).filter(
            Opening.id.in_(opening_ids)
        )
    )
    members = {
        member.id: member
        for member in session.query(Member).filter(Member.id.in_(member_ids))
    }

    subjects = {}
    for log in logs:
        extra = log.reference_extra or {}
        label, url = f"{log.type.label} #{log.reference_id}", None
        if log.type == HistoryLog.EntityType.OPENING:
            start = opening_starts.get(log.reference_id) or extra.get("start")
            url = day_url(start)
        elif log.type == HistoryLog.EntityType.VISIT:
            url = day_url(opening_starts.get(extra.get("opening_id")))
        elif log.type == HistoryLog.EntityType.MEMBER:
            member = members.get(log.reference_id)
            if member:
                label = str(member)
            if member and not member.is_deleted:
                url = flask.url_for(".member_edit", id=member.id)
        elif log.type == HistoryLog.EntityType.AVAILABILITY:
            member = members.get(extra.get("member_id"))
            label = f"{log.type.label} de {member or '?'}"
            url = day_url(extra.get("date"))
        subjects[log.id] = (label, url)
    return subjects


def day_url(value: datetime.date | str | None) -> str | None:
    if not value:
        return None
    if isinstance(value, str):
        value = datetime.date.fromisoformat(value[:10])
    return flask.url_for(
        ".calendar_day",
        month=value.strftime("%Y-%m"),
        day=value.strftime("%d"),
    )
