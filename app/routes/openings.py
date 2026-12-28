import datetime

import flask
import sqlalchemy.orm
from flask import Response
from pydantic import BaseModel, Field

from app import app, private, routes, history, db
from app.db import HistoryLog, Opening, Visit, Member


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


class OpeningMemberModel(BaseModel):
    member_id: int = Field(alias="id")
    nick: str | None
    full_name: str


@private.post("/api/openings/<id>/members/")
def add_opening_member(id):
    with app.session() as s:
        opening = s.query(Opening).get(id)
        member_id = flask.request.json["member_id"]
        member = s.query(Member).get(member_id)
        s.greate(
            Visit,
            filter={"opening": opening, "member": member, "is_staffing": False},
        )
        s.commit()


@private.post("/api/openings/<opening_id>/members/<member_id>/invitees")
def add_invitee(opening_id, member_id):
    with app.session() as s:
        visit = Visit(opening_id=opening_id, invited_by_id=member_id)
        s.add(visit)
        s.commit()
    return "", 204


@private.post("/api/openings/<id>/staff/")
def add_opening_staff(id):
    with app.session() as s:
        s.greate(
            Visit,
            filter={
                "opening_id": int(id),
                "member_id": int(flask.request.json["member_id"]),
                "is_staffing": True,
            },
        )
        s.commit()
    return Response(status=204)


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
    return app.render("_history", logs=visit.history)


@private.get("/api/openings/<int:id>/history/html")
def opening_history(id):
    with app.session() as s:
        opening = (
            s.query(Opening)
            .options(
                sqlalchemy.orm.selectinload(Opening.history).selectinload(
                    HistoryLog.author
                )
            )
            .get(id)
        )
        if not opening:
            return Response(status=404)
    return app.render("_history", logs=opening.history)


@private.patch("/api/visits/<id>")
def update_visit(id):
    with app.session(immediate=True) as s:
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
        history.log(s, visit, before=before, after=after)
        s.commit()


@private.patch("/api/openings/<id>")
def update_opening(id):
    with app.session(immediate=True) as s:
        opening = s.query(Opening).get(id)
        if not opening:
            return Response(status=404)
        before = db.snapshot(opening)
        for key in ("start", "end"):
            if key in flask.request.json:
                value = datetime.datetime.fromisoformat(flask.request.json[key])
                setattr(opening, key, value)
        if "scope" in flask.request.json:
            opening.scope = Opening.Scope(flask.request.json["scope"])
        if "note" in flask.request.json:
            opening.note = flask.request.json["note"].strip() or None
        for key in ("price_per_hour", "free_after_hours"):
            if key not in flask.request.json:
                continue
            try:
                value = float(flask.request.json[key])
            except (TypeError, ValueError):
                return Response(f"Valeur invalide pour {key}.", status=400)
            if value < 0:
                return Response(f"{key} ne peut pas être négatif.", status=400)
            setattr(opening, key, value)
        if opening.end <= opening.start:
            return Response(
                "La fin doit être après le début de l'ouverture.", status=400
            )
        after = db.snapshot(opening)
        history.log(s, opening, before=before, after=after)
        s.commit()
    return Response(status=204)
