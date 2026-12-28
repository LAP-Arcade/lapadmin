import unicodedata
from collections import Counter
from datetime import UTC, date, datetime
from uuid import uuid4

import flask
import sqlalchemy.orm
from flask_wtf import FlaskForm
from wtforms import BooleanField, EmailField, StringField
from wtforms.validators import DataRequired, ValidationError

from app import app, db, history, pager, private, routes, visit_stats
from app.db import HistoryLog, Member, Opening, Visit
from app.visit_stats import VisitStats


@private.get("/members/")
def members():
    search_terms = normalize_search(flask.request.args.get("q", "")).split()
    staff_only = "staff" in flask.request.args
    with app.session() as s:
        members = s.query(Member).filter(~Member.is_deleted).all()
        total = len(members)
        members = [
            member
            for member in members
            if (member.is_staff or not staff_only)
            and matches_search(member, search_terms)
        ]
        members.sort(key=lambda x: x.short_name.lower())
        members_page = pager.paginate(members)
        load_list_details(s, members_page.items)
        stats = {}
        for member in members_page.items:
            kinds = visit_stats.available_kinds(member, member.visits)
            stats[member.id] = (
                VisitStats.compute(visit_stats.of_kinds(member.visits, kinds)),
                kinds,
            )
        deleted_members = (
            s.query(Member)
            .filter(Member.is_deleted)
            .options(
                sqlalchemy.orm.selectinload(Member.history).selectinload(
                    HistoryLog.author
                )
            )
            .order_by(Member.deleted_at.desc())
            .all()
        )
        return app.render(
            "members",
            members_page=members_page,
            stats=stats,
            KINDS=visit_stats.KINDS,
            WEEKDAY_OPTIONS=visit_stats.WEEKDAY_OPTIONS,
            MONTH_OPTIONS=visit_stats.MONTH_OPTIONS,
            total=total,
            staff_only=staff_only,
            deleted_members=deleted_members,
        )


def load_list_details(session, members: list[Member]):
    session.query(Member).filter(
        Member.id.in_([member.id for member in members])
    ).options(
        sqlalchemy.orm.selectinload(Member.history).selectinload(
            HistoryLog.author
        ),
        sqlalchemy.orm.selectinload(Member.visits).selectinload(Visit.opening),
    ).all()


def normalize_search(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    without_accents = (c for c in decomposed if not unicodedata.combining(c))
    return "".join(without_accents).lower()


def matches_search(member: Member, terms: list[str]) -> bool:
    text = normalize_search(f"{member.short_name} {member.full_name or ''}")
    return all(term in text for term in terms)


class MemberEditForm(FlaskForm):
    first_name = StringField("Prénom")
    last_name = StringField("Nom de famille")
    email = EmailField("Email")
    nick = StringField("Pseudo")
    is_member = BooleanField("Adhérent")
    is_staff = BooleanField("Staff")
    discord_id = StringField(
        "ID Discord", filters=[lambda value: (value or "").strip() or None]
    )

    def validate_discord_id(self, field):
        if field.data and not field.data.isdigit():
            raise ValidationError(
                "doit être l'identifiant numérique, pas le pseudo Discord"
            )


def is_discord_id_available(form, member_id=None) -> bool:
    if not form.discord_id.data:
        return True
    with app.session() as s:
        owner = (
            s.query(Member)
            .filter(
                Member.discord_id == form.discord_id.data,
                Member.id != member_id,
            )
            .first()
        )
    if owner:
        form.discord_id.errors.append(f"déjà utilisé par {owner}")
        return False
    return True


def is_staff_change_allowed(form, member) -> bool:
    if member.id == flask.request.user.id and not form.is_staff.data:
        form.is_staff.errors.append(
            "impossible de retirer son propre accès staff"
        )
        return False
    return True


@private.route("/members/<int:id>/")
def member_edit(id):
    with app.session() as s:
        member = (
            s.query(Member)
            .filter_by(id=id)
            .options(
                sqlalchemy.orm.selectinload(Member.history).selectinload(
                    HistoryLog.author
                )
            )
            .first()
        )
    if not member or member.is_deleted:
        flask.abort(404)

    form = MemberEditForm(obj=member)

    is_valid = (
        form.validate_on_submit()
        and is_discord_id_available(form, member.id)
        and is_staff_change_allowed(form, member)
    )
    if not is_valid:
        with app.session() as s:
            visits = (
                s.query(Visit)
                .filter(Visit.member_id == id)
                .join(Opening)
                .options(sqlalchemy.orm.contains_eager(Visit.opening))
                .order_by(Opening.start.desc())
                .all()
            )
            invitee_counts = Counter(
                v.opening_id
                for v in s.query(Visit).filter(Visit.invited_by_id == id)
            )
        has_staffing = "staffing" in visit_stats.available_kinds(member, visits)
        kinds = requested_kinds() if has_staffing else {"visit"}
        return app.render(
            "member",
            form=form,
            member=member,
            self_edit_link_form=FlaskForm(),
            visits_page=pager.paginate(visits, anchor="visits"),
            invitee_counts=invitee_counts,
            stats=VisitStats.compute(
                visit_stats.of_kinds(visits_in_requested_range(visits), kinds),
                requested_weekdays(),
                requested_months(),
            ),
            has_staffing=has_staffing,
            kinds=kinds,
            KINDS=visit_stats.KINDS,
            WEEKDAY_OPTIONS=visit_stats.WEEKDAY_OPTIONS,
            MONTH_OPTIONS=visit_stats.MONTH_OPTIONS,
        )

    with app.session() as s:
        before = db.snapshot(member)
        member.first_name = form.first_name.data
        member.last_name = form.last_name.data
        member.email = form.email.data
        member.nick = form.nick.data
        member.is_staff = form.is_staff.data
        member.discord_id = form.discord_id.data
        if form.is_member.data:
            member.mark_as_member()
        s.add(member)
        history.log(s, member, before=before, after=db.snapshot(member))
        s.commit()
        flask.flash(f"Profil du membre {member} enregistré")

    return flask.redirect(".members")


@private.get("/api/members/stats/html")
def all_members_stats():
    with app.session() as s:
        visits = (
            s.query(Visit)
            .options(sqlalchemy.orm.selectinload(Visit.opening))
            .all()
        )
        kinds = requested_kinds()
        return app.render(
            "_visit_stats",
            stats=VisitStats.compute(
                visit_stats.of_kinds(visits_in_requested_range(visits), kinds),
                requested_weekdays(),
                requested_months(),
            ),
            kinds=kinds,
        )


@private.get("/api/members/<int:id>/stats/html")
def member_charts(id):
    with app.session() as s:
        member = s.get(Member, id)
        if not member or member.is_deleted:
            flask.abort(404)
        visits = (
            s.query(Visit)
            .filter(Visit.member_id == id)
            .options(sqlalchemy.orm.selectinload(Visit.opening))
            .all()
        )
        kinds = visit_stats.available_kinds(member, visits)
        stats = VisitStats.compute(visit_stats.of_kinds(visits, kinds))
        return app.render("_visit_charts", stats=stats)


def requested_kinds() -> set[str]:
    kind = flask.request.args.get("kind")
    return {kind} if kind in visit_stats.KINDS else set(visit_stats.KINDS)


def visits_in_requested_range(visits: list[Visit]) -> list[Visit]:
    args = flask.request.args
    after = args.get("after", type=date.fromisoformat)
    before = args.get("before", type=date.fromisoformat)
    return [
        visit
        for visit in visits
        if (not after or visit.opening.start.date() >= after)
        and (not before or visit.opening.start.date() <= before)
    ]


def requested_weekdays() -> set[int]:
    return requested_numbers("weekday", range(len(visit_stats.WEEKDAYS)))


def requested_months() -> set[int]:
    return requested_numbers("month", range(1, len(visit_stats.MONTHS) + 1))


def requested_numbers(arg: str, allowed: range) -> set[int]:
    return {
        int(value)
        for value in flask.request.args.getlist(arg)
        if value.isdigit() and int(value) in allowed
    }


@private.post("/members/<int:id>/edit/")
def member_self_edit_generate(id):
    form = FlaskForm()
    with app.session() as s:
        member = s.query(Member).filter_by(id=id).first()
        if not member or member.is_deleted:
            flask.abort(404)
        if not form.validate_on_submit():
            flask.abort(400)
        before = db.snapshot(member)
        member.self_edit_uuid = str(uuid4())
        s.add(member)
        history.log(s, member, before=before, after=db.snapshot(member))
        s.commit()
        flask.flash("Lien d'édition à usage unique généré")
    return flask.redirect(flask.url_for(".member_edit", id=id))


@private.post("/members/<int:id>/edit/delete/")
def member_self_edit_link_delete(id):
    form = FlaskForm()
    with app.session() as s:
        member = s.query(Member).filter_by(id=id).first()
        if not member or member.is_deleted:
            flask.abort(404)
        if not form.validate_on_submit():
            flask.abort(400)
        before = db.snapshot(member)
        member.self_edit_uuid = None
        s.add(member)
        history.log(s, member, before=before, after=db.snapshot(member))
        s.commit()
        flask.flash("Lien d'édition à usage unique supprimé")
    return flask.redirect(flask.url_for(".member_edit", id=id))


@private.route("/members/<int:id>/delete/")
def member_delete(id):
    # We don't actually delete the entry: we anonymize it to be able to keep the history of openings/visits.
    form = FlaskForm()
    back = flask.url_for(".members")
    with app.session() as s:
        member = s.query(Member).filter_by(id=id).first()
        if not member or member.is_deleted:
            flask.abort(404)
        if not form.validate_on_submit():
            return app.render("delete", form=form, entity=member, back=back)
        old_member = repr(member)
        before = db.snapshot(member)
        for field in Member.PERSONAL_FIELDS:
            setattr(member, field, None)
        member.deleted_at = datetime.now(UTC)
        s.add(member)
        history.log(s, member, before=before, after=db.snapshot(member))
        history.redact(s, member, Member.PERSONAL_FIELDS)
        s.commit()
        flask.flash(f"Entité {old_member} supprimée")
    return flask.redirect(back)


@private.route("/members/new/")
def member_new():
    form = MemberEditForm(nick=flask.request.args.get("nick"))

    if not (form.validate_on_submit() and is_discord_id_available(form)):
        return app.render("member", form=form, title="Nouveau membre")

    with app.session() as s:
        member = Member()
        member.first_name = form.first_name.data
        member.last_name = form.last_name.data
        member.email = form.email.data
        member.nick = form.nick.data
        member.is_staff = form.is_staff.data
        member.discord_id = form.discord_id.data
        if form.is_member.data:
            member.member_since = date.today()
        if not (member.full_name or member.nick):
            flask.flash("Impossible de créer un membre sans nom")
            return app.render("member", form=form)
        s.add(member)
        s.flush()
        history.log(s, member, after=db.snapshot(member))
        s.commit()
        flask.flash(f"Profil du membre {member} enregistré")
        if back := routes.get_back_url(search=member.short_name):
            return flask.redirect(back)

    return flask.redirect(".members")


class MemberSelfEditForm(FlaskForm):
    first_name = StringField("Prénom", validators=[DataRequired()])
    last_name = StringField("Nom de famille", validators=[DataRequired()])
    email = EmailField("Email", validators=[DataRequired()])
    nick = StringField("Pseudo")
    accept_rules = BooleanField(validators=[DataRequired()])


# Not registered on the `private` blueprint: this page must be reachable
# without being logged in, using its single-use uuid as the only credential.
@app.route("/members/form/<uuid>/")
def member_self_edit(uuid):
    with app.session() as s:
        member = s.query(Member).filter_by(self_edit_uuid=uuid).first()
    if not member or member.is_deleted:
        flask.abort(404)

    form = MemberSelfEditForm()
    form.process(flask.request.form, obj=member)
    was_member = member.is_member
    if was_member:
        form.accept_rules.validators = []

    if not form.validate_on_submit():
        return app.render("member_self_edit", form=form, member=member)

    with app.session() as s:
        before = db.snapshot(member)
        member.first_name = form.first_name.data
        member.last_name = form.last_name.data
        member.email = form.email.data
        member.nick = form.nick.data
        member.self_edit_uuid = None
        if not was_member:
            member.mark_as_member()
        s.add(member)
        history.log(s, member, before=before, after=db.snapshot(member))
        s.commit()

        return app.render("member_self_edit", member=member, saved=True)


@app.route("/members/form/<uuid>/qr")
def member_self_edit_qr(uuid):
    with app.session() as s:
        member = s.query(Member).filter_by(self_edit_uuid=uuid).first()
    if not member or member.is_deleted:
        flask.abort(404)

    self_edit_url = flask.url_for("member_self_edit", uuid=uuid, _external=True)
    return app.render("member_self_edit_qr", self_edit_url=self_edit_url)
