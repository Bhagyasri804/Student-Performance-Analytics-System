from flask import Blueprint, abort, current_app, g, render_template, request

from analytics.admin_analytics import get_admin_dashboard_data
from analytics.attendance_filters import filter_attendance, VALID_ATTENDANCE_STATUSES
from analytics.monthly_attendance import summarize_months
from analytics.mark_filters import ALLOWED_RESULTS, RESULT_OPTIONS, filter_marks
from analytics.mark_sorting import sort_marks, parse_subject_id, MARK_SORT_OPTIONS, MARK_SORT_KEYS
from analytics.grading import (
    ALLOWED_SUBJECT_SORTS, SUBJECT_SORT_OPTIONS, sort_subject_performance,
)
from analytics.student_analytics import get_student_dashboard_data
from analytics.teacher_analytics import get_teacher_dashboard_data
from auth_utils import (
    ROLE_ADMIN, ROLE_STUDENT, ROLE_TEACHER,
    get_teacher_scope, login_required, roles_required
)
from database import get_connection

dashboard_bp = Blueprint("dashboard", __name__)


def _get_student_data_or_403():
    student_id = g.user["student_id"]
    if not student_id:
        abort(
            403,
            description="No student record is linked to this account."
        )
    data = get_student_dashboard_data(
        current_app.config["DATABASE"], student_id
    )
    if data is None:
        abort(
            403,
            description="Linked student record could not be found."
        )
    return data


def _get_teacher_data():
    connection = get_connection(current_app.config["DATABASE"])
    try:
        scope = get_teacher_scope(connection, g.user)
        teacher = scope["teacher"]
    finally:
        connection.close()

    if teacher is None:
        return None
    return get_teacher_dashboard_data(
        current_app.config["DATABASE"], teacher["id"]
    )


# ------------------------------------------------------------------
# Admin Dashboard
# ------------------------------------------------------------------
@dashboard_bp.route("/admin/dashboard")
@login_required
@roles_required(ROLE_ADMIN)
def admin_dashboard():
    dashboard_data = get_admin_dashboard_data(current_app.config["DATABASE"])
    return render_template("admin_dashboard.html", dashboard=dashboard_data)


# ------------------------------------------------------------------
# Teacher Dashboard & Scoped Pages
# ------------------------------------------------------------------
@dashboard_bp.route("/teacher/dashboard")
@login_required
@roles_required(ROLE_TEACHER)
def teacher_dashboard():
    dashboard_data = _get_teacher_data()
    return render_template("teacher_dashboard.html", dashboard=dashboard_data)


@dashboard_bp.route("/teacher/classes")
@login_required
@roles_required(ROLE_TEACHER)
def teacher_classes():
    dashboard_data = _get_teacher_data()
    return render_template("teacher_classes.html", dashboard=dashboard_data)


# ------------------------------------------------------------------
# Student Dashboard & Personal Pages (strictly scoped to g.user.student_id)
# ------------------------------------------------------------------
@dashboard_bp.route("/student/dashboard")
@login_required
@roles_required(ROLE_STUDENT)
def student_dashboard():
    data = _get_student_data_or_403()
    return render_template("student_dashboard.html", dashboard=data)


@dashboard_bp.route("/student/profile")
@login_required
@roles_required(ROLE_STUDENT)
def student_profile():
    data = _get_student_data_or_403()
    return render_template("student_profile.html", dashboard=data)


@dashboard_bp.route("/student/marks")
@login_required
@roles_required(ROLE_STUDENT)
def student_marks():
    data = _get_student_data_or_403()
    subject_filter = request.args.get("subject_id", "").strip()
    exam_filter = request.args.get("exam_name", "").strip()
    result_filter = request.args.get("result", "")
    sort = request.args.get("sort", "")
    if sort not in MARK_SORT_KEYS:
        sort = ""
    try:
        subject_id = parse_subject_id(subject_filter)
    except ValueError as error:
        abort(400, description=str(error))
    if result_filter and result_filter not in ALLOWED_RESULTS:
        abort(400, description="Invalid result filter.")

    marks = data["marks"]
    if subject_id is not None:
        marks = [m for m in marks if m["subject_id"] == subject_id]
    if exam_filter:
        marks = [
            m for m in marks
            if m["exam_name"].lower() == exam_filter.lower()
        ]

    return render_template(
        "student_marks.html",
        dashboard=data,
        marks=sort_marks(filter_marks(marks, result_filter), sort),
        sort=sort,
        sort_options=MARK_SORT_OPTIONS,
        result_filter=result_filter,
        result_options=RESULT_OPTIONS,
        subject_filter=subject_filter,
        exam_filter=exam_filter,
    )


@dashboard_bp.route("/student/attendance")
@login_required
@roles_required(ROLE_STUDENT)
def student_attendance():
    data = _get_student_data_or_403()
    month = request.args.get("month", "").strip()
    status = request.args.get("status", "").strip()
    try:
        records = filter_attendance(data["attendance_records"], month, status)
    except ValueError as error:
        abort(400, description=str(error))
    return render_template("student_attendance.html", dashboard=data, records=records,
                           month=month, status=status, statuses=VALID_ATTENDANCE_STATUSES,
                           monthly_attendance=summarize_months(data["attendance_records"]))


@dashboard_bp.route("/student/performance")
@login_required
@roles_required(ROLE_STUDENT)
def student_performance():
    data = _get_student_data_or_403()
    raw_sort = request.args.get("sort", "").strip()
    sort = raw_sort if raw_sort in ALLOWED_SUBJECT_SORTS else ""
    sorted_subjects = sort_subject_performance(data["subject_summary"], sort)
    return render_template(
        "student_performance.html",
        dashboard=data,
        subjects=sorted_subjects,
        sort=sort,
        sort_options=SUBJECT_SORT_OPTIONS,
    )


@dashboard_bp.route("/student/reports")
@login_required
@roles_required(ROLE_STUDENT)
def student_reports():
    data = _get_student_data_or_403()
    return render_template("student_reports.html", dashboard=data)
