import flask

from app import db
from app.db import HistoryLog


def log(subject, *, author=None, before=None, after=None):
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

    entry = HistoryLog(
        type=entity_type,
        reference_id=reference_id,
        reference_extra=reference_extra,
        author=author,
        before=before,
        after=after,
    )
    with db.session() as s:
        s.add(entry)
        s.commit()
