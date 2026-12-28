import secrets
from functools import wraps
from urllib.parse import urlparse, unquote

from flask import (
    abort, current_app, flash, g, redirect, request, session, url_for
)

from database import get_connection

ROLE_ADMIN = "Admin"
ROLE_TEACHER = "Teacher"
ROLE_STUDENT = "Student"

# Target dashboard endpoints for all three roles.
ROLE_DASHBOARD_ENDPOINTS = {
    ROLE_ADMIN: "dashboard.admin_dashboard",
    ROLE_TEACHER: "dashboard.teacher_dashboard",
    ROLE_STUDENT: "dashboard.student_dashboard",
}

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
    if not isinstance(expected, str) or not isinstance(submitted, str):
        return False
    if not expected.isascii() or not submitted.isascii():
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
    if not isinstance(target, str) or not target or len(target) > 2048:
        return False
    if any(ord(char) < 32 or ord(char) == 127 for char in target):
        return False
    try:
        parsed = urlparse(target)
    except ValueError:
        return False
    decoded_path = unquote(parsed.path)
    return (
        parsed.scheme == ""
        and parsed.netloc == ""
        and target.startswith("/")
        and not target.startswith("//")
        and decoded_path.startswith("/")
        and not decoded_path.startswith("//")
        and "\\" not in target
        and "\\" not in decoded_path
        and not any(ord(char) < 32 or ord(char) == 127 for char in decoded_path)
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


def get_teacher_record(connection, user_id):
    return connection.execute("""
        SELECT id, user_id, employee_id, full_name, email, department, created_at
        FROM teachers
        WHERE user_id = ?
    """, (user_id,)).fetchone()


def get_teacher_assigned_classes(connection, teacher_id):
    if not teacher_id:
        return []
    rows = connection.execute("""
        SELECT class_name
        FROM teacher_class_assignments
        WHERE teacher_id = ?
        ORDER BY class_name COLLATE NOCASE
    """, (teacher_id,)).fetchall()
    return [row["class_name"] for row in rows]


def get_teacher_assigned_subject_ids(connection, teacher_id):
    if not teacher_id:
        return []
    rows = connection.execute("""
        SELECT subject_id
        FROM teacher_subject_assignments
        WHERE teacher_id = ?
        ORDER BY subject_id
    """, (teacher_id,)).fetchall()
    return [row["subject_id"] for row in rows]


def get_teacher_scope(connection, user):
    if not user or user["role"] != ROLE_TEACHER:
        return {"teacher": None, "classes": [], "subject_ids": []}
    teacher = get_teacher_record(connection, user["id"])
    if teacher is None:
        return {"teacher": None, "classes": [], "subject_ids": []}
    return {
        "teacher": teacher,
        "classes": get_teacher_assigned_classes(connection, teacher["id"]),
        "subject_ids": get_teacher_assigned_subject_ids(
            connection, teacher["id"]
        ),
    }


def can_teacher_access_student(connection, teacher_id, student_id):
    if not teacher_id or not student_id:
        return False
    row = connection.execute("""
        SELECT students.id
        FROM students
        JOIN teacher_class_assignments tca
          ON tca.class_name = students.class_name COLLATE NOCASE
        WHERE tca.teacher_id = ? AND students.id = ?
    """, (teacher_id, student_id)).fetchone()
    return row is not None


def can_teacher_access_subject(connection, teacher_id, subject_id):
    if not teacher_id or not subject_id:
        return False
    row = connection.execute("""
        SELECT id
        FROM teacher_subject_assignments
        WHERE teacher_id = ? AND subject_id = ?
    """, (teacher_id, subject_id)).fetchone()
    return row is not None


def can_teacher_access_class(connection, teacher_id, class_name):
    if not teacher_id or not class_name:
        return False
    row = connection.execute("""
        SELECT id
        FROM teacher_class_assignments
        WHERE teacher_id = ? AND class_name = ? COLLATE NOCASE
    """, (teacher_id, class_name)).fetchone()
    return row is not None


def can_teacher_access_mark(connection, teacher_id, mark_id):
    if not teacher_id or not mark_id:
        return False
    row = connection.execute("""
        SELECT marks.id
        FROM marks
        JOIN students ON students.id = marks.student_id
        JOIN teacher_class_assignments tca
          ON tca.class_name = students.class_name COLLATE NOCASE
         AND tca.teacher_id = ?
        JOIN teacher_subject_assignments tsa
          ON tsa.subject_id = marks.subject_id
         AND tsa.teacher_id = ?
        WHERE marks.id = ?
    """, (teacher_id, teacher_id, mark_id)).fetchone()
    return row is not None
