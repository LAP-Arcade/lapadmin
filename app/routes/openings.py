import datetime

import flask
import sqlalchemy.orm
from flask import Response
from pydantic import BaseModel, Field

from app import app, private, routes, history, db
from app.db import HistoryLog, Opening, Visit, Visitor


@private.route("/openings/<id>/delete/")
def opening_delete(id):
    with app.session() as s:
        opening = s.query(Opening).get(id)
        month = opening.start.strftime("%Y-%m")
        day = opening.start.strftime("%d")
        back = flask.url_for(".calendar_day", month=month, day=day)
        if opening.visits:
            flask.flash(
                "Impossible de supprimer une journée contenant des visites.",
                "error",
            )
            return flask.redirect(back)
    return routes.create_delete_response(Opening, back, id=id)


class OpeningVisitorModel(BaseModel):
    visitor_id: int = Field(alias="id")
    nick: str | None
    full_name: str


@private.post("/api/openings/<id>/visitors/")
def add_opening_visitor(id):
    with app.session() as s:
        opening = s.query(Opening).get(id)
        visitor_id = flask.request.json["visitor_id"]
        visitor = s.query(Visitor).get(visitor_id)
        s.greate(Visit, filter={"opening": opening, "visitor": visitor})
        s.commit()


@private.post("/api/openings/<opening_id>/visitors/<visitor_id>/invitees")
def add_invitee(opening_id, visitor_id):
    with app.session() as s:
        visit = Visit(opening_id=opening_id, invited_by_id=visitor_id)
        s.add(visit)
        s.commit()
    return "", 204


@private.delete("/api/visits/<id>")
def delete_visit(id):
    with app.session() as s:
        visit = s.query(Visit).get(id)
        s.delete(visit)
        s.commit()


@private.get("/api/visits/<id>")
def get_visit(id):
    with app.session() as s:
        visit = s.query(Visit).get(id)
        if not visit:
            return Response(status=404)
        return {
            "duration": f"{visit.duration.seconds // 3600}h{visit.duration.seconds // 60 % 60}",
        }


@private.get("/api/visits/<int:id>/history/html")
def visit_history(id):
    with app.session() as s:
        visit = (
            s.query(Visit)
            .options(
                sqlalchemy.orm.selectinload(Visit.history).selectinload(
                    HistoryLog.author
                )
            )
            .get(id)
        )
        if not visit:
            return Response(status=404)
    return app.render("_visit_history", logs=visit.history)


@private.patch("/api/visits/<id>")
def update_visit(id):
    with app.session() as s:
        visit = s.query(Visit).get(id)
        before = db.snapshot(visit)
        if "paid" in flask.request.json:
            visit.paid = bool(flask.request.json["paid"])
        if "billed_amount" in flask.request.json:
            value = flask.request.json["billed_amount"]
            visit.billed_amount = (
                float(value) if value not in (None, "") else None
            )
        if "note" in flask.request.json:
            value = flask.request.json["note"]
            visit.note = value.strip() or None
        for key in ("entry", "exit"):
            if key not in flask.request.json:
                continue
            value = flask.request.json.get(key)
            if not value:
                setattr(visit, key, None)
                continue
            hour, minute = value.split(":")
            value = visit.opening.start.replace(
                hour=int(hour), minute=int(minute)
            )
            spans_midnight = (
                visit.opening.end.date() > visit.opening.start.date()
            )
            if spans_midnight and value < (
                visit.opening.start - datetime.timedelta(hours=2)
            ):
                value = value + datetime.timedelta(days=1)
            setattr(visit, key, value)
        after = db.snapshot(visit)
        s.commit()
        if after:
            history.log(
                visit,
                before=before,
                after=after,
            )
