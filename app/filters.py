from datetime import datetime, timedelta

from arrow import Arrow

from app import app


@app.template_filter("format_duration")
def format_duration(td: timedelta) -> str:
    total_minutes = int(td.total_seconds() / 60)
    hours = total_minutes // 60
    mins = total_minutes % 60
    if hours > 0:
        return f"{hours}h{mins:02d}" if mins else f"{hours}h"
    return f"{mins}min"


@app.template_filter("arrow")
def arrow(value, func="humanize", arg=None, locale="fr") -> str:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
        obj = Arrow.fromdatetime(value)
    elif isinstance(value, datetime):
        obj = Arrow.fromdatetime(value)
    elif isinstance(value, Arrow):
        obj = value
    else:
        raise TypeError(f"Unsupported type: {type(value)} for {value}")
    f = getattr(obj, func)
    if func == "to":
        return f(arg)
    if arg:
        return f(arg, locale=locale)
    return f(locale=locale)


@app.template_filter("repr")
def repr_(value) -> str:
    return repr(value)


def parse_history_datetime(value) -> datetime | None:
    if not isinstance(value, str) or len(value) < 16 or value[10] != "T":
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


@app.template_filter("history_value")
def history_value(value, with_date=True) -> str:
    if value is None:
        return "∅"
    if isinstance(value, bool):
        return "oui" if value else "non"
    if parsed := parse_history_datetime(value):
        format = "D MMM YYYY HH:mm" if with_date else "HH:mm"
        return arrow(parsed, "format", format)
    return str(value)


@app.template_global("history_change")
def history_change(before, after) -> tuple[str, str]:
    before_datetime = parse_history_datetime(before)
    after_datetime = parse_history_datetime(after)
    with_date = not (
        before_datetime
        and after_datetime
        and before_datetime.date() == after_datetime.date()
    )
    return (
        history_value(before, with_date=with_date),
        history_value(after, with_date=with_date),
    )
