import secrets
from functools import wraps
from urllib.parse import urlparse

from flask import (
    abort, current_app, flash, g, redirect, request, session, url_for
)

from database import get_connection

ROLE_ADMIN = "Admin"
ROLE_TEACHER = "Teacher"
ROLE_STUDENT = "Student"

# Target dashboard endpoints for upcoming dashboard blueprints.
# When registered in the app, login automatically redirects to these.
ROLE_DASHBOARD_ENDPOINTS = {
    ROLE_ADMIN: "dashboard.admin_dashboard",
    ROLE_TEACHER: "dashboard.teacher_dashboard",
    ROLE_STUDENT: "dashboard.student_dashboard",
}

# Existing authorized fallback endpoints used until dashboards are built.
ROLE_FALLBACK_ENDPOINTS = {
    ROLE_ADMIN: "students.list_students",
    ROLE_TEACHER: "students.list_students",
    ROLE_STUDENT: "analytics.subject_performance",
}

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def generate_csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_token():
    expected = session.get("_csrf_token")
    submitted = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
    )
    if not expected or not submitted:
        return False
    return secrets.compare_digest(expected, submitted)


def protect_csrf():
    if request.method in STATE_CHANGING_METHODS:
        if not validate_csrf_token():
            abort(
                400,
                description=(
                    "Invalid or missing CSRF token. "
                    "Please refresh the page and try again."
                )
            )


def load_current_user():
    g.user = None
    user_id = session.get("user_id")
    if not user_id:
        return

    connection = get_connection(current_app.config["DATABASE"])
    try:
        user = connection.execute("""
            SELECT id, full_name, email, username, role, student_id
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()
    finally:
        connection.close()

    if user is None:
        session.clear()
        return

    g.user = user


def login_user(user):
    # Clear existing session first to prevent session fixation attacks.
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    generate_csrf_token()


def logout_user():
    session.clear()
    g.user = None


def is_safe_redirect_url(target):
    if not target:
        return False
    parsed = urlparse(target)
    return (
        parsed.scheme == ""
        and parsed.netloc == ""
        and target.startswith("/")
        and not target.startswith("//")
        and "\\" not in target
    )


def get_dashboard_url(role):
    dashboard_endpoint = ROLE_DASHBOARD_ENDPOINTS.get(role)
    if dashboard_endpoint and dashboard_endpoint in current_app.view_functions:
        return url_for(dashboard_endpoint)

    fallback_endpoint = ROLE_FALLBACK_ENDPOINTS.get(role)
    if fallback_endpoint and fallback_endpoint in current_app.view_functions:
        return url_for(fallback_endpoint)

    return url_for("auth.login")


def _redirect_to_login():
    next_url = (
        request.full_path if request.query_string else request.path
    )
    flash("Please sign in to access this page.", "error")
    return redirect(url_for("auth.login", next=next_url))


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            return _redirect_to_login()
        return view(*args, **kwargs)

    return wrapped_view


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            user = g.get("user")
            if user is None:
                return _redirect_to_login()
            if user["role"] not in allowed_roles:
                abort(
                    403,
                    description=(
                        "You do not have permission to access this page."
                    )
                )
            return view(*args, **kwargs)

        return wrapped_view

    return decorator
