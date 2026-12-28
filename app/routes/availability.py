import datetime

import flask
import sqlalchemy.orm
from arrow import Arrow

from app import app, private, routes
from app.db import Availability, PreferredAvailability
from app.routes import months


@private.post("/api/availability/<date>/")
def set_availability(date):
    print(date)
    date = datetime.date.fromisoformat(date)
    with app.session() as s:
        member_id = flask.request.user.id
        availability_type = flask.request.json["type"]
        action = s.greate(
            Availability, filter={"member_id": member_id, "date": date}
        )
        if not availability_type:
            s.delete(action.instance)
        else:
            action.instance.type = availability_type
        s.commit()
        availabilities = (
            s.query(Availability)
            .filter(Availability.date == date)
            .options(sqlalchemy.orm.selectinload(Availability.member))
            .all()
        )
    day = months.Day(
        date=Arrow.fromdate(date), openings=[], availabilities=availabilities
    )
    return app.render("_availability_summary", day=day)


@private.put("/api/me/week/")
def set_preferred_week():
    types = flask.request.json["types"]
    if len(types) != 7:
        return flask.Response(status=400)
    member_id = flask.request.user.id
    with app.session() as s:
        s.query(PreferredAvailability).filter_by(member_id=member_id).delete()
        s.add_all(
            PreferredAvailability(
                member_id=member_id,
                weekday=weekday,
                type=Availability.Type(availability_type),
            )
            for weekday, availability_type in enumerate(types)
            if availability_type
        )
        s.commit()
    return flask.Response(status=204)
