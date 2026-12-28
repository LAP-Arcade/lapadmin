import flask
import sqlalchemy.orm

from app.db import HistoryLog


def get(session, subject_type, id=None, **extra) -> list[HistoryLog]:
    return (
        session.query(HistoryLog)
        .filter(HistoryLog.matching(subject_type, id, **extra))
        .options(sqlalchemy.orm.selectinload(HistoryLog.author))
        .order_by(HistoryLog.datetime.desc())
        .all()
    )


def log(session, subject, *, author=None, before=None, after=None):
    """
    Adds the entry to the session without committing, so it is saved in the
    same transaction as the change it describes.
    """
    entity_type = HistoryLog.entity_type_of(subject)
    reference_id, reference_extra = HistoryLog.reference_of(subject)

    if not author and flask.has_request_context():
        author = getattr(flask.request, "user", None)

    if before is not None and after is not None:
        unchanged = (
            key
            for key in before.keys() & after.keys()
            if before[key] == after[key]
        )
        for key in unchanged:
            before.pop(key)
            after.pop(key)
        if not before and not after:
            return

    session.add(
        HistoryLog(
            type=entity_type,
            reference_id=reference_id,
            reference_extra=reference_extra,
            # Not the instance: attaching the request's user to this session
            # would expire it on commit, breaking the page rendering after it
            author_id=author.id if author else None,
            before=before,
            after=after,
        )
    )



def redact(session, subject, keys):
    """
    Replaces the values of `keys` in all of the subject's entries, including
    the ones pending in the session.
    """
    session.flush()
    for entry in subject.history:
        entry.before = redacted(entry.before, keys)
        entry.after = redacted(entry.after, keys)


def redacted(values: dict | None, keys) -> dict | None:
    if values is None:
        return None
    return {
        key: "[REDACTED]" if key in keys and value is not None else value
        for key, value in values.items()
    }
