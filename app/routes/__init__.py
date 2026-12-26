import urllib.parse

import flask
from flask_wtf import FlaskForm

from app import app


def get_back_url(**with_params: str) -> str | None:
    back = flask.request.args.get("back", "")
    if not back.startswith("/") or back.startswith("//"):
        return None
    parts = urllib.parse.urlsplit(back)
    query = urllib.parse.parse_qsl(parts.query) + list(with_params.items())
    return parts._replace(query=urllib.parse.urlencode(query)).geturl()


def create_delete_response(model, back, **search):
    form = FlaskForm()

    with app.session() as s:
        entity = s.query(model).filter_by(**search).first()
        if not form.validate_on_submit():
            return app.render("delete", form=form, entity=entity, back=back)
        s.delete(entity)
        s.commit()
        flask.flash(f"Entité {entity!r} supprimée")
    return flask.redirect(back)
