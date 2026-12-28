from flask import Blueprint, render_template, current_app, g, abort, request

from analytics.admin_analytics import (
    get_admin_dashboard_data,
    get_attendance_vs_marks,
)
from analytics.grading import calculate_grade, grade_badge_class, SUBJECT_SORT_OPTIONS, ALLOWED_SUBJECT_SORTS
from analytics.subject_filters import filter_subjects
from analytics.subject_analysis import get_subject_analysis
from analytics.record_coverage import class_record_coverage
from analytics.teacher_analytics import get_teacher_dashboard_data
from auth_utils import (
    ROLE_ADMIN, ROLE_STUDENT, ROLE_TEACHER,
    get_teacher_scope, roles_required
)
from database import get_connection

analytics_bp = Blueprint(
    "analytics",
    __name__,
    url_prefix="/analytics"
)


def _decorate_subjects(rows):
    decorated = []
    for row in rows:
        item = dict(row)
        grade = calculate_grade(item["average_percentage"])
        item["grade"] = grade
        item["grade_badge"] = grade_badge_class(grade)
        decorated.append(item)
    return decorated


@analytics_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def overview():
    user = g.user
    db_path = current_app.config["DATABASE"]

    if user["role"] == ROLE_TEACHER:
        connection = get_connection(db_path)
        try:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            att_vs_marks = get_attendance_vs_marks(
                connection,
                classes=scope["classes"],
                subject_ids=scope["subject_ids"],
            )
        finally:
            connection.close()

        data = (
            get_teacher_dashboard_data(db_path, teacher["id"])
            if teacher is not None
            else None
        )
        return render_template(
            "analytics_overview.html",
            is_teacher=True,
            data=data,
            att_vs_marks=att_vs_marks,
        )

    data = get_admin_dashboard_data(db_path)
    connection = get_connection(db_path)
    try:
        att_vs_marks = get_attendance_vs_marks(connection)
    finally:
        connection.close()

    return render_template(
        "analytics_overview.html",
        is_teacher=False,
        data=data,
        att_vs_marks=att_vs_marks,
    )


@analytics_bp.route("/subjects")
@roles_required(ROLE_ADMIN, ROLE_TEACHER, ROLE_STUDENT)
def subject_performance():
    search = request.args.get("search", "").strip()[:150]
    sort = request.args.get("sort", "")
    if sort not in ALLOWED_SUBJECT_SORTS:
        sort = ""

    def render_subjects(subjects, personal=False):
        return render_template("subject_analysis.html", subjects=filter_subjects(subjects, search, sort),
                               personal=personal, search=search, sort=sort, sort_options=SUBJECT_SORT_OPTIONS)

    user = g.user
    db_path = current_app.config["DATABASE"]

    if user["role"] == ROLE_TEACHER:
        connection = get_connection(db_path)
        try:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
        finally:
            connection.close()

        data = (
            get_teacher_dashboard_data(db_path, teacher["id"])
            if teacher is not None
            else None
        )
        subjects = _decorate_subjects(
            data["subject_performance"] if data else []
        )
        return render_subjects(subjects)

    if user["role"] == ROLE_STUDENT:
        if not user["student_id"]:
            abort(403, description="No student record is linked to this account.")
        subjects = _decorate_subjects(get_subject_analysis(db_path, user["student_id"]))
        return render_subjects(subjects, personal=True)

    subjects = _decorate_subjects(get_subject_analysis(db_path))
    return render_subjects(subjects)


@analytics_bp.route("/coverage")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def record_coverage():
    connection = get_connection(current_app.config["DATABASE"])
    try:
        classes = subject_ids = None
        if g.user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, g.user)
            classes, subject_ids = scope["classes"], scope["subject_ids"]
        rows = class_record_coverage(connection, classes, subject_ids)
    finally:
        connection.close()
    return render_template("record_coverage.html", rows=rows)
