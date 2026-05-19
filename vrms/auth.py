from __future__ import annotations

from functools import wraps

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .db import get_db
from .services import AuthService, ValidationError


auth_bp = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return view(**kwargs)

    return wrapped_view


def roles_required(*allowed_roles: str):
    def decorator(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if session.get("role_name") not in allowed_roles:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("web.dashboard"))
            return view(**kwargs)

        return wrapped_view

    return decorator


@auth_bp.route("/", methods=["GET"])
def root():
    if "user_id" in session:
        return redirect(url_for("web.dashboard"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        auth_service = AuthService(get_db())
        try:
            user = auth_service.authenticate(
                request.form.get("username", "").strip(),
                request.form.get("password", ""),
            )
            session.clear()
            session["user_id"] = user.user_id
            session["username"] = user.username
            session["role_name"] = user.role_name
            return redirect(url_for("web.dashboard"))
        except ValidationError as exc:
            flash(str(exc), "error")
    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
