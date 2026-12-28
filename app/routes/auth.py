from flask import request

from app import app, private
from app.db import AuthToken, Member


@private.before_request
def check_login():
    if not app.config.get("DISCORD_CLIENT_ID"):
        with app.session() as s:
            request.user = s.query(Member).filter(Member.is_staff).first()
        return
    cookie = request.cookies.get("auth")
    redirect = app.redirect("login")
    request.user = None
    if not cookie:
        return redirect
    with app.session() as session:
        token = AuthToken.validate(session, cookie)
        if not token:
            return redirect
        user = token.member
    if not user.is_staff:
        return redirect
    request.user = user
