import csv
import io
from datetime import date

from flask import (
    Blueprint, Response, abort, current_app, g, render_template,
    request, send_file
)
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from analytics.grading import calculate_grade, calculate_percentage
from analytics.mark_filters import ALLOWED_RESULTS, matches_result
from analytics.date_ranges import attendance_date_conditions
from analytics.attendance_filters import VALID_ATTENDANCE_STATUSES
from search_utils import contains_pattern
from auth_utils import (
    ROLE_ADMIN, ROLE_STUDENT, ROLE_TEACHER,
    can_teacher_access_class, can_teacher_access_subject, can_teacher_access_student,
    get_teacher_scope, roles_required
)
from database import get_connection

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")

VALID_REPORTS = ("students", "subjects", "classes", "attendance", "marks")
VALID_FORMATS = ("csv", "xlsx")


def _sanitize_cell(value):
    """Prevent spreadsheet formula injection on exported string values."""
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n"))
        or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def _build_csv_response(filename, headers, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([_sanitize_cell(v) for v in headers])
    for row in rows:
        writer.writerow([_sanitize_cell(v) for v in row])

    return Response(
        buffer.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}.csv"'
        },
    )


def _build_xlsx_response(filename, title, headers, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append([_sanitize_cell(v) for v in headers])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="234E70")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30
    for row in rows:
        ws.append([_sanitize_cell(v) for v in row])

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for index, column in enumerate(ws.iter_cols(), start=1):
        longest = max((len(str(cell.value)) for cell in column if cell.value is not None), default=0)
        ws.column_dimensions[get_column_letter(index)].width = max(12, min(45, longest + 3))

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)

    return send_file(
        stream,
        as_attachment=True,
        download_name=f"{filename}.xlsx",
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )


def _in_clause(values):
    return ",".join("?" for _ in values)


@reports_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER, ROLE_STUDENT)
def reports_hub():
    user = g.user
    connection = get_connection(current_app.config["DATABASE"])
    try:
        class_options = []
        subject_options = []

        if user["role"] == ROLE_ADMIN:
            class_options = [
                r["class_name"]
                for r in connection.execute(
                    "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
                ).fetchall()
            ]
            subject_options = connection.execute(
                "SELECT id, subject_code, subject_name FROM subjects ORDER BY subject_name COLLATE NOCASE"
            ).fetchall()
        elif user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            class_options = scope["classes"]
            if scope["subject_ids"]:
                ph = _in_clause(scope["subject_ids"])
                subject_options = connection.execute(f"""
                    SELECT id, subject_code, subject_name
                    FROM subjects WHERE id IN ({ph})
                    ORDER BY subject_name COLLATE NOCASE
                """, scope["subject_ids"]).fetchall()
    finally:
        connection.close()

    return render_template(
        "reports.html",
        class_options=class_options,
        subject_options=subject_options,
    )


@reports_bp.route("/export/<report_type>/<fmt>")
@roles_required(ROLE_ADMIN, ROLE_TEACHER, ROLE_STUDENT)
def export_report(report_type, fmt):
    if report_type not in VALID_REPORTS or fmt not in VALID_FORMATS:
        abort(400, description="Unsupported report type or export format.")

    user = g.user
    class_filter = request.args.get("class_name", "").strip()
    subject_filter_raw = request.args.get("subject_id", "").strip()
    subject_filter = None
    if subject_filter_raw:
        try:
            subject_filter = int(subject_filter_raw)
            if not 1 <= subject_filter <= 2**63 - 1:
                raise ValueError
        except ValueError:
            abort(400, description="Invalid subject filter.")

    student_filter = None
    raw_student = request.args.get("student_id", "").strip()
    if raw_student:
        if report_type not in ("students", "marks", "attendance"):
            abort(400, description="Student filtering is unavailable for this report.")
        try:
            student_filter = int(raw_student)
            if not 1 <= student_filter <= 2**63 - 1:
                raise ValueError
        except ValueError:
            abort(400, description="Invalid student filter.")
        if user["role"] == ROLE_STUDENT and user["student_id"] != student_filter:
            abort(403, description="You may only export your own records.")

    marks_filters = {}
    if report_type == "marks":
        result = request.args.get("result", "")
        if result and result not in ALLOWED_RESULTS:
            abort(400, description="Invalid result filter.")
        marks_filters = {"exam_filter": request.args.get("exam_name", "").strip(),
                         "marks_result": result, "marks_search": request.args.get("search", "").strip()}

    attendance_filters = {}
    if report_type == "attendance":
        start = request.args.get("start_date", "").strip()
        end = request.args.get("end_date", "").strip()
        exact = request.args.get("attendance_date", "").strip()
        status = request.args.get("status", "")
        try:
            clauses, params = attendance_date_conditions(start, end)
            if exact:
                extra_clauses, extra_params = attendance_date_conditions(exact, exact)
                clauses.extend(extra_clauses)
                params.extend(extra_params)
        except ValueError as error:
            abort(400, description=str(error))
        if status and status not in VALID_ATTENDANCE_STATUSES:
            abort(400, description="Invalid attendance status.")
        attendance_filters = {"attendance_clauses": clauses, "attendance_params": params,
                              "attendance_status": status, "attendance_search": request.args.get("search", "").strip()}

    # Strict Student RBAC: only own students/marks/attendance reports allowed!
    if user["role"] == ROLE_STUDENT:
        if report_type in ("subjects", "classes"):
            abort(
                403,
                description="Students are not authorized to export school-wide reports."
            )
        if not user["student_id"]:
            abort(403, description="No student record is linked to this account.")

    connection = get_connection(current_app.config["DATABASE"])
    try:
        teacher_classes = None
        teacher_subject_ids = None

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            teacher_classes = scope["classes"]
            teacher_subject_ids = scope["subject_ids"]

            if student_filter is not None and (
                teacher is None or not can_teacher_access_student(connection, teacher["id"], student_filter)
            ):
                abort(403, description="You are not authorized for this student.")

            if class_filter and (
                teacher is None
                or not can_teacher_access_class(
                    connection, teacher["id"], class_filter
                )
            ):
                abort(403, description="You are not authorized for this class.")
            if subject_filter is not None and (
                teacher is None
                or not can_teacher_access_subject(
                    connection, teacher["id"], subject_filter
                )
            ):
                abort(403, description="You are not authorized for this subject.")

        headers, rows, title = _query_report_data(
            connection,
            report_type,
            user,
            class_filter=class_filter,
            subject_filter=subject_filter,
            student_filter=student_filter,
            teacher_classes=teacher_classes,
            teacher_subject_ids=teacher_subject_ids,
            **attendance_filters,
            **marks_filters,
        )
    finally:
        connection.close()

    filename = f"{report_type}_report_{date.today().isoformat()}"
    if fmt == "csv":
        response = _build_csv_response(filename, headers, rows)
    else:
        response = _build_xlsx_response(filename, title, headers, rows)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _query_report_data(
    connection,
    report_type,
    user,
    class_filter="",
    subject_filter=None,
    student_filter=None,
    teacher_classes=None,
    teacher_subject_ids=None,
    attendance_clauses=(),
    attendance_params=(),
    attendance_status="",
    attendance_search="",
    exam_filter="",
    marks_result="",
    marks_search="",
):
    role = user["role"]

    if report_type == "students":
        headers = [
            "Roll Number", "Student Name", "Class",
            "Exams Recorded", "Average (%)", "Overall Grade",
            "Attendance Days", "Present Days", "Attendance (%)",
        ]
        where = []
        params = []
        marks_sub_filter = ""
        marks_sub_params = []

        if role == ROLE_STUDENT:
            where.append("students.id = ?")
            params.append(user["student_id"])
        elif role == ROLE_TEACHER:
            if not teacher_classes:
                return headers, [], "Student Report"
            ph = _in_clause(teacher_classes)
            where.append(f"students.class_name COLLATE NOCASE IN ({ph})")
            params.extend(teacher_classes)
            if teacher_subject_ids:
                sph = _in_clause(teacher_subject_ids)
                marks_sub_filter = f" AND marks.subject_id IN ({sph})"
                marks_sub_params.extend(teacher_subject_ids)
            else:
                marks_sub_filter = " AND 1 = 0"

        if student_filter is not None:
            where.append("students.id = ?")
            params.append(student_filter)

        if class_filter and role != ROLE_STUDENT:
            where.append("students.class_name = ? COLLATE NOCASE")
            params.append(class_filter)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        sql_rows = connection.execute(f"""
            SELECT
                students.roll_number,
                students.name,
                students.class_name,
                (
                    SELECT COUNT(*) FROM marks
                    WHERE marks.student_id = students.id {marks_sub_filter}
                ) AS exams_recorded,
                (
                    SELECT ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                    FROM marks
                    WHERE marks.student_id = students.id {marks_sub_filter}
                ) AS avg_pct,
                (
                    SELECT COUNT(*) FROM attendance
                    WHERE attendance.student_id = students.id
                ) AS att_total,
                (
                    SELECT SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END)
                    FROM attendance
                    WHERE attendance.student_id = students.id
                ) AS att_present
            FROM students
            {where_sql}
            ORDER BY students.name COLLATE NOCASE
        """, [*marks_sub_params, *marks_sub_params, *params]).fetchall()

        rows = []
        for r in sql_rows:
            att_total = r["att_total"] or 0
            att_present = r["att_present"] or 0
            att_pct = (
                round(att_present * 100.0 / att_total, 2)
                if att_total > 0 else "N/A"
            )
            avg_pct = r["avg_pct"] if r["avg_pct"] is not None else "N/A"
            rows.append([
                r["roll_number"],
                r["name"],
                r["class_name"],
                r["exams_recorded"],
                avg_pct,
                calculate_grade(r["avg_pct"]),
                att_total,
                att_present,
                att_pct,
            ])
        return headers, rows, "Student Report"

    if report_type == "subjects":
        headers = [
            "Subject Code", "Subject Name", "Students",
            "Exam Entries", "Average (%)", "Highest (%)", "Lowest (%)", "Grade"
        ]
        where = []
        params = []
        join_filter = ""
        join_params = []

        if role == ROLE_TEACHER:
            if not teacher_subject_ids:
                return headers, [], "Subject Report"
            sph = _in_clause(teacher_subject_ids)
            where.append(f"subjects.id IN ({sph})")
            params.extend(teacher_subject_ids)
            if teacher_classes:
                cph = _in_clause(teacher_classes)
                join_filter = f" WHERE students.class_name COLLATE NOCASE IN ({cph})"
                join_params.extend(teacher_classes)
            else:
                join_filter = " WHERE 1 = 0"

        if subject_filter is not None:
            where.append("subjects.id = ?")
            params.append(subject_filter)

        if class_filter:
            if join_filter:
                join_filter += " AND students.class_name = ? COLLATE NOCASE"
            else:
                join_filter = " WHERE students.class_name = ? COLLATE NOCASE"
            join_params.append(class_filter)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        sql_rows = connection.execute(f"""
            SELECT
                subjects.subject_code,
                subjects.subject_name,
                COUNT(DISTINCT m.student_id) AS student_count,
                COUNT(m.id) AS exam_count,
                ROUND(AVG(m.marks_obtained * 100.0 / m.max_marks), 2) AS avg_pct,
                ROUND(MAX(m.marks_obtained * 100.0 / m.max_marks), 2) AS max_pct,
                ROUND(MIN(m.marks_obtained * 100.0 / m.max_marks), 2) AS min_pct
            FROM subjects
            LEFT JOIN (
                SELECT marks.*
                FROM marks
                JOIN students ON students.id = marks.student_id
                {join_filter}
            ) m ON m.subject_id = subjects.id
            {where_sql}
            GROUP BY subjects.id, subjects.subject_code, subjects.subject_name
            ORDER BY avg_pct DESC, subjects.subject_name COLLATE NOCASE
        """, [*join_params, *params]).fetchall()

        rows = [
            [
                r["subject_code"],
                r["subject_name"],
                r["student_count"],
                r["exam_count"],
                r["avg_pct"] if r["avg_pct"] is not None else "N/A",
                r["max_pct"] if r["max_pct"] is not None else "N/A",
                r["min_pct"] if r["min_pct"] is not None else "N/A",
                calculate_grade(r["avg_pct"]),
            ]
            for r in sql_rows
        ]
        return headers, rows, "Subject Report"

    if report_type == "classes":
        headers = [
            "Class", "Students", "Marks Entries",
            "Average (%)", "Pass Rate (%)", "Grade"
        ]
        where = []
        params = []
        marks_clause = ""
        marks_params = []

        if role == ROLE_TEACHER:
            if not teacher_classes:
                return headers, [], "Class Report"
            cph = _in_clause(teacher_classes)
            where.append(f"students.class_name COLLATE NOCASE IN ({cph})")
            params.extend(teacher_classes)
            if teacher_subject_ids:
                sph = _in_clause(teacher_subject_ids)
                marks_clause = f" AND marks.subject_id IN ({sph})"
                marks_params.extend(teacher_subject_ids)
            else:
                marks_clause = " AND 1 = 0"

        if class_filter:
            where.append("students.class_name = ? COLLATE NOCASE")
            params.append(class_filter)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        sql_rows = connection.execute(f"""
            SELECT
                students.class_name,
                COUNT(DISTINCT students.id) AS student_count,
                COUNT(marks.id) AS exam_count,
                ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2) AS avg_pct,
                SUM(
                    CASE WHEN marks.id IS NOT NULL
                          AND (marks.marks_obtained * 100.0 / marks.max_marks) >= 40
                         THEN 1 ELSE 0 END
                ) AS pass_entries
            FROM students
            LEFT JOIN marks ON marks.student_id = students.id {marks_clause}
            {where_sql}
            GROUP BY students.class_name
            ORDER BY avg_pct DESC, students.class_name COLLATE NOCASE
        """, [*marks_params, *params]).fetchall()

        rows = []
        for r in sql_rows:
            ec = r["exam_count"] or 0
            pr = round((r["pass_entries"] or 0) * 100.0 / ec, 2) if ec > 0 else "N/A"
            rows.append([
                r["class_name"],
                r["student_count"],
                ec,
                r["avg_pct"] if r["avg_pct"] is not None else "N/A",
                pr,
                calculate_grade(r["avg_pct"]),
            ])
        return headers, rows, "Class Report"

    if report_type == "attendance":
        headers = [
            "Date", "Roll Number", "Student Name", "Class", "Status"
        ]
        where = []
        params = []

        if role == ROLE_STUDENT:
            where.append("attendance.student_id = ?")
            params.append(user["student_id"])
        elif role == ROLE_TEACHER:
            if not teacher_classes:
                return headers, [], "Attendance Report"
            cph = _in_clause(teacher_classes)
            where.append(f"students.class_name COLLATE NOCASE IN ({cph})")
            params.extend(teacher_classes)

        if student_filter is not None:
            where.append("attendance.student_id = ?")
            params.append(student_filter)

        if class_filter and role != ROLE_STUDENT:
            where.append("students.class_name = ? COLLATE NOCASE")
            params.append(class_filter)

        where.extend(attendance_clauses)
        params.extend(attendance_params)
        if attendance_status:
            where.append("attendance.status = ?")
            params.append(attendance_status)
        if attendance_search:
            where.append("(students.name LIKE ? ESCAPE '\\' OR students.roll_number LIKE ? ESCAPE '\\')")
            params.extend([contains_pattern(attendance_search)] * 2)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        sql_rows = connection.execute(f"""
            SELECT
                attendance.attendance_date,
                students.roll_number,
                students.name,
                students.class_name,
                attendance.status
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            {where_sql}
            ORDER BY attendance.attendance_date DESC, students.name COLLATE NOCASE
        """, params).fetchall()

        rows = [
            [
                r["attendance_date"],
                r["roll_number"],
                r["name"],
                r["class_name"],
                r["status"],
            ]
            for r in sql_rows
        ]
        return headers, rows, "Attendance Report"

    # report_type == "marks"
    headers = [
        "Roll Number", "Student Name", "Class",
        "Subject Code", "Subject Name", "Exam",
        "Marks Obtained", "Max Marks", "Percentage (%)", "Grade"
    ]
    where = []
    params = []

    if role == ROLE_STUDENT:
        where.append("marks.student_id = ?")
        params.append(user["student_id"])
    elif role == ROLE_TEACHER:
        if not teacher_classes or not teacher_subject_ids:
            return headers, [], "Marks Report"
        cph = _in_clause(teacher_classes)
        sph = _in_clause(teacher_subject_ids)
        where.append(f"students.class_name COLLATE NOCASE IN ({cph})")
        params.extend(teacher_classes)
        where.append(f"marks.subject_id IN ({sph})")
        params.extend(teacher_subject_ids)

    if student_filter is not None:
        where.append("marks.student_id = ?")
        params.append(student_filter)

    if class_filter and role != ROLE_STUDENT:
        where.append("students.class_name = ? COLLATE NOCASE")
        params.append(class_filter)

    if subject_filter is not None:
        where.append("marks.subject_id = ?")
        params.append(subject_filter)

    if exam_filter:
        where.append("marks.exam_name = ? COLLATE NOCASE")
        params.append(exam_filter)
    if marks_search:
        where.append("""(students.name LIKE ? ESCAPE '\\'
            OR students.roll_number LIKE ? ESCAPE '\\'
            OR subjects.subject_name LIKE ? ESCAPE '\\'
            OR subjects.subject_code LIKE ? ESCAPE '\\'
            OR marks.exam_name LIKE ? ESCAPE '\\')""")
        params.extend([contains_pattern(marks_search)] * 5)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    sql_rows = connection.execute(f"""
        SELECT
            students.roll_number,
            students.name,
            students.class_name,
            subjects.subject_code,
            subjects.subject_name,
            marks.exam_name,
            marks.marks_obtained,
            marks.max_marks
        FROM marks
        JOIN students ON students.id = marks.student_id
        JOIN subjects ON subjects.id = marks.subject_id
        {where_sql}
        ORDER BY students.name COLLATE NOCASE,
                 subjects.subject_name COLLATE NOCASE,
                 marks.exam_name COLLATE NOCASE
    """, params).fetchall()

    rows = []
    for r in sql_rows:
        pct = calculate_percentage(r["marks_obtained"], r["max_marks"])
        if not matches_result(pct, marks_result):
            continue
        rows.append([
            r["roll_number"],
            r["name"],
            r["class_name"],
            r["subject_code"],
            r["subject_name"],
            r["exam_name"],
            r["marks_obtained"],
            r["max_marks"],
            pct,
            calculate_grade(pct),
        ])
    return headers, rows, "Marks Report"
