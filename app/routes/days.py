from datetime import datetime

import flask
import sqlalchemy.orm
from flask_wtf import FlaskForm
from wtforms import SelectField, StringField
from wtforms.validators import DataRequired

from app import app, db, history, private
from app.db import Availability, HistoryLog, Opening, Visit, member
from app.db.visit import BILLING_MINIMUM_MINUTES, BILLING_SEGMENT_MINUTES


def get_translated_scopes() -> dict[str, str]:
    return {scope.name: scope.label for scope in Opening.Scope}


class CreateOpeningForm(FlaskForm):
    start_date = StringField(validators=[DataRequired()], label="Date de début")
    start_time = StringField(
        validators=[DataRequired()], label="Heure de début"
    )
    end_date = StringField(validators=[DataRequired()], label="Date de fin")
    end_time = StringField(validators=[DataRequired()], label="Heure de fin")
    scope = SelectField(
        validators=[DataRequired()],
        label="Type d'ouverture",
        choices=[
            (scope, label) for scope, label in get_translated_scopes().items()
        ],
    )


@private.route("/calendar/<month>/<day>/")
def calendar_day(month, day):
    date = f"{month}-{day}"
    form = CreateOpeningForm()
    form.start_date.data = date
    if form.validate_on_submit():
        datetime_format = "%Y-%m-%d %H:%M"
        start_date = datetime.strptime(
            f"{form.start_date.data} {form.start_time.data}", datetime_format
        )
        end_date = datetime.strptime(
            f"{form.end_date.data} {form.end_time.data}", datetime_format
        )
        with app.session() as s:
            opening = Opening(
                start=start_date,
                end=end_date,
                scope=Opening.Scope[form.scope.data],
            )
            s.add(opening)
            s.flush()
            history.log(s, opening, after=db.snapshot(opening))
            s.commit()
            flask.flash(f"L'ouverture du {start_date} a été crée.")

    with app.session() as s:
        openings = (
            s.query(Opening)
            .filter(
                (
                    (Opening.start >= date)
                    & (Opening.start <= f"{date} 23:59:59")
                )
                | ((Opening.end >= date) & (Opening.end <= f"{date} 23:59:59")),
            )
            .options(
                sqlalchemy.orm.selectinload(Opening.history).selectinload(
                    HistoryLog.author
                ),
                sqlalchemy.orm.selectinload(
                    Opening.deleted_visits_history
                ).selectinload(HistoryLog.author),
                sqlalchemy.orm.selectinload(Opening.deleted_visits_history)
                .selectinload(HistoryLog.subject_history)
                .selectinload(HistoryLog.author),
                sqlalchemy.orm.selectinload(Opening.visits).selectinload(
                    Visit.member
                ),
                sqlalchemy.orm.selectinload(Opening.visits).selectinload(
                    Visit.invited_by
                ),
                sqlalchemy.orm.selectinload(Opening.visits).selectinload(
                    Visit.bills
                ),
                sqlalchemy.orm.selectinload(Opening.visits).selectinload(
                    Visit.opening
                ),
                sqlalchemy.orm.selectinload(Opening.visits)
                .selectinload(Visit.history)
                .selectinload(HistoryLog.author),
            )
            .all()
        )
        availabilities = (
            s.query(Availability)
            .filter(Availability.date == datetime.fromisoformat(date).date())
            .options(sqlalchemy.orm.selectinload(Availability.member))
            .all()
        )
        availability_history = history.get(s, Availability, date=date)
        deleted_openings = (
            s.query(HistoryLog)
            .filter(
                HistoryLog.matching(Opening),
                HistoryLog.action == HistoryLog.Action.DELETE,
                HistoryLog.reference_extra["start"]
                .as_string()
                .startswith(date),
            )
            .options(
                sqlalchemy.orm.selectinload(HistoryLog.author),
                sqlalchemy.orm.selectinload(HistoryLog.subject_history)
                .selectinload(HistoryLog.author),
            )
            .order_by(HistoryLog.datetime.desc())
            .all()
        )

    available_staff = {
        "Ouverture": sorted(
            (
                a.member
                for a in availabilities
                if a.type
                in (Availability.Type.OPENING, Availability.Type.ALL_DAY)
            ),
            key=lambda member: str(member).lower(),
        ),
        "Fermeture": sorted(
            (
                a.member
                for a in availabilities
                if a.type
                in (Availability.Type.CLOSING, Availability.Type.ALL_DAY)
            ),
            key=lambda member: str(member).lower(),
        ),
    }

    def get_day_info(current: datetime, compare: datetime) -> str:
        diff = (compare.date() - current.date()).days
        return f"+{diff}" if diff > 0 else f"{diff}" if diff < 0 else ""

    date_time = datetime.fromisoformat(f"{date}T00:00:00")
    openings = [
        (
            opening,
            get_day_info(date_time, opening.start),
            get_day_info(date_time, opening.end),
        )
        for opening in openings
    ]

    form.end_date.data = form.end_date.data or date

    return app.render(
        "day",
        form=form,
        openings=openings,
        available_staff=available_staff,
        availability_history=availability_history,
        deleted_openings=deleted_openings,
        date=date,
        members=member.get_input_list(),
        staff=member.get_input_list(staff_only=True),
        billing_segment_minutes=BILLING_SEGMENT_MINUTES,
        billing_minimum_minutes=BILLING_MINIMUM_MINUTES,
    )
