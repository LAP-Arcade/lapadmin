import flask

from app.db import HistoryLog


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
            author=author,
            before=before,
            after=after,
        )
    )
