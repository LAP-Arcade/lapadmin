import datetime

import flask
import sqlalchemy.orm
from arrow import Arrow

from app import app, private, routes
from app.db import Availability
from app.routes import months


@private.post("/api/availability/<date>/")
def set_availability(date):
    print(date)
    date = datetime.date.fromisoformat(date)
    with app.session() as s:
        staff_id = flask.request.user.id
        availability_type = flask.request.json["type"]
        action = s.greate(
            Availability, filter={"staff_id": staff_id, "date": date}
        )
        if not availability_type:
            s.delete(action.instance)
        else:
            action.instance.type = availability_type
        s.commit()
        availabilities = (
            s.query(Availability)
            .filter(Availability.date == date)
            .options(sqlalchemy.orm.selectinload(Availability.staff))
            .all()
        )
    day = months.Day(
        date=Arrow.fromdate(date), openings=[], availabilities=availabilities
    )
    return app.render("_availability_summary", day=day)
