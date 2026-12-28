import sqlite3
from datetime import date

from flask import (
    Blueprint, abort, current_app, flash, g, redirect, render_template,
    request, url_for
)

from analytics.date_ranges import attendance_date_conditions
from auth_utils import (
    ROLE_ADMIN, ROLE_TEACHER,
    can_teacher_access_class, can_teacher_access_student,
    get_teacher_scope, roles_required
)
from database import get_connection
from search_utils import contains_pattern

attendance_bp = Blueprint("attendance", __name__, url_prefix="/attendance")

VALID_STATUSES = ("Present", "Absent", "Late")


def get_db():
    return get_connection(current_app.config["DATABASE"])


def _is_valid_date(date_str):
    try:
        return date.fromisoformat(date_str).isoformat() == date_str
    except (ValueError, TypeError):
        return False


@attendance_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_attendance():
    search = request.args.get("search", "").strip()
    class_filter = request.args.get("class_name", "").strip()
    date_filter = request.args.get("attendance_date", "").strip()
    status_filter = request.args.get("status", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    try:
        period_clauses, period_params = attendance_date_conditions(start_date, end_date)
        if date_filter:
            exact_clauses, exact_params = attendance_date_conditions(date_filter, date_filter)
            period_clauses.extend(exact_clauses)
            period_params.extend(exact_params)
    except ValueError as error:
        abort(400, description=str(error))
    if status_filter and status_filter not in VALID_STATUSES:
        abort(400, description="Invalid attendance status.")
    user = g.user

    connection = get_db()
    try:
        where = ["(students.name LIKE ? ESCAPE '\\' OR students.roll_number LIKE ? ESCAPE '\\')"]
        params = [contains_pattern(search), contains_pattern(search)]
        summary_where = ["(students.name LIKE ? ESCAPE '\\' OR students.roll_number LIKE ? ESCAPE '\\')"]
        summary_params = [contains_pattern(search), contains_pattern(search)]

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            classes = scope["classes"]
            class_options = classes
            if not classes:
                return render_template(
                    "attendance.html",
                    records=[],
                    student_summaries=[],
                    search=search,
                    class_filter=class_filter,
                    date_filter=date_filter,
                    start_date=start_date,
                    end_date=end_date,
                    status_filter=status_filter,
                    class_options=[],
                    teacher_unassigned=True,
                )
            ph = ",".join("?" for _ in classes)
            clause = f"students.class_name COLLATE NOCASE IN ({ph})"
            where.append(clause)
            params.extend(classes)
            summary_where.append(clause)
            summary_params.extend(classes)
        else:
            class_options = [
                r["class_name"]
                for r in connection.execute(
                    "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
                ).fetchall()
            ]

        if class_filter:
            where.append("students.class_name = ? COLLATE NOCASE")
            params.append(class_filter)
            summary_where.append("students.class_name = ? COLLATE NOCASE")
            summary_params.append(class_filter)

        where.extend(period_clauses)
        params.extend(period_params)
        summary_join = "".join(" AND " + clause for clause in period_clauses)

        if status_filter in VALID_STATUSES:
            where.append("attendance.status = ?")
            params.append(status_filter)

        records = connection.execute(f"""
            SELECT
                attendance.id,
                attendance.student_id,
                attendance.attendance_date,
                attendance.status,
                attendance.created_at,
                students.roll_number,
                students.name AS student_name,
                students.class_name
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            WHERE {' AND '.join(where)}
            ORDER BY attendance.attendance_date DESC,
                     students.name COLLATE NOCASE
        """, params).fetchall()

        sum_rows = connection.execute(f"""
            SELECT
                students.id AS student_id,
                students.roll_number,
                students.name,
                students.class_name,
                COUNT(attendance.id) AS total_days,
                SUM(CASE WHEN attendance.status = 'Present' THEN 1 ELSE 0 END) AS present_days,
                SUM(CASE WHEN attendance.status = 'Absent' THEN 1 ELSE 0 END) AS absent_days,
                SUM(CASE WHEN attendance.status = 'Late' THEN 1 ELSE 0 END) AS late_days
            FROM students
            LEFT JOIN attendance ON attendance.student_id = students.id {summary_join}
            WHERE {' AND '.join(summary_where)}
            GROUP BY students.id, students.roll_number, students.name, students.class_name
            ORDER BY students.name COLLATE NOCASE
        """, [*period_params, *summary_params]).fetchall()

        student_summaries = []
        for row in sum_rows:
            total = row["total_days"] or 0
            present = row["present_days"] or 0
            student_summaries.append({
                "student_id": row["student_id"],
                "roll_number": row["roll_number"],
                "name": row["name"],
                "class_name": row["class_name"],
                "total_days": total,
                "present_days": present,
                "absent_days": row["absent_days"] or 0,
                "late_days": row["late_days"] or 0,
                "percentage": round(present * 100.0 / total, 2) if total > 0 else None,
            })
    finally:
        connection.close()

    return render_template(
        "attendance.html",
        records=records,
        student_summaries=student_summaries,
        search=search,
        class_filter=class_filter,
        date_filter=date_filter,
        start_date=start_date,
        end_date=end_date,
        status_filter=status_filter,
        class_options=class_options,
        teacher_unassigned=False,
    )


@attendance_bp.route("/record", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def record_attendance():
    user = g.user
    selected_date = request.values.get(
        "attendance_date", date.today().isoformat()
    ).strip()
    selected_class = request.values.get("class_name", "").strip()
    connection = get_db()

    try:
        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            class_options = scope["classes"]
            if teacher is None or not class_options:
                return render_template(
                    "attendance_form.html",
                    record=None,
                    students=[],
                    class_options=[],
                    selected_date=selected_date,
                    selected_class=selected_class,
                    teacher_unassigned=True,
                )
        else:
            teacher = None
            class_options = [
                r["class_name"]
                for r in connection.execute(
                    "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
                ).fetchall()
            ]

        if request.method == "POST":
            mode = request.form.get("mode", "single")
            attendance_date = request.form.get("attendance_date", "").strip()

            if not _is_valid_date(attendance_date):
                flash("Please enter a valid date (YYYY-MM-DD).", "error")
            elif mode not in ("single", "bulk"):
                flash("Please select a valid attendance recording mode.", "error")
            elif mode == "bulk":
                target_class = request.form.get("class_name", "").strip()
                if user["role"] == ROLE_TEACHER and (
                    not target_class
                    or not can_teacher_access_class(
                        connection, teacher["id"], target_class
                    )
                ):
                    abort(
                        403,
                        description="You are not assigned to this class."
                    )

                student_rows = connection.execute(
                    "SELECT id FROM students WHERE class_name = ? COLLATE NOCASE",
                    (target_class,)
                ).fetchall() if target_class else []

                saved = 0
                skipped = 0
                unselected = 0
                for srow in student_rows:
                    status = request.form.get(f"status_{srow['id']}", "").strip()
                    if status not in VALID_STATUSES:
                        unselected += 1
                        continue
                    try:
                        connection.execute("""
                            INSERT INTO attendance (student_id, attendance_date, status)
                            VALUES (?, ?, ?)
                        """, (srow["id"], attendance_date, status))
                        saved += 1
                    except sqlite3.IntegrityError:
                        skipped += 1

                connection.commit()
                if saved:
                    msg = f"Recorded attendance for {saved} student(s) on {attendance_date}."
                    if skipped:
                        msg += f" Skipped {skipped} duplicate entry/entries."
                    if unselected:
                        msg += f" Omitted {unselected} student(s) without a valid status."
                    flash(msg, "success")
                    return redirect(url_for("attendance.list_attendance"))
                flash(
                    "No new attendance records saved (entries may already exist for this date).",
                    "error"
                )
            else:
                try:
                    student_id = int(request.form.get("student_id", ""))
                except (ValueError, TypeError):
                    flash("Please select a valid student.", "error")
                    student_id = None

                status = request.form.get("status", "").strip()
                if student_id is not None:
                    student_exists = connection.execute(
                        "SELECT id FROM students WHERE id = ?", (student_id,)
                    ).fetchone()
                    if not student_exists:
                        flash("Selected student does not exist.", "error")
                    elif status not in VALID_STATUSES:
                        flash("Please select Present, Absent, or Late.", "error")
                    elif user["role"] == ROLE_TEACHER and not can_teacher_access_student(
                        connection, teacher["id"], student_id
                    ):
                        abort(
                            403,
                            description="You are not authorized to record attendance for this student."
                        )
                    else:
                        try:
                            connection.execute("""
                                INSERT INTO attendance (student_id, attendance_date, status)
                                VALUES (?, ?, ?)
                            """, (student_id, attendance_date, status))
                            connection.commit()
                            flash("Attendance recorded successfully.", "success")
                            return redirect(url_for("attendance.list_attendance"))
                        except sqlite3.IntegrityError:
                            flash(
                                "Attendance already exists for this student and date.",
                                "error"
                            )

        # Fetch student options scoped by role & optional class filter
        params = []
        where = []
        if user["role"] == ROLE_TEACHER:
            ph = ",".join("?" for _ in class_options)
            where.append(f"class_name COLLATE NOCASE IN ({ph})")
            params.extend(class_options)
        if selected_class:
            where.append("class_name = ? COLLATE NOCASE")
            params.append(selected_class)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        students = connection.execute(f"""
            SELECT id, roll_number, name, class_name
            FROM students
            {where_sql}
            ORDER BY name COLLATE NOCASE
        """, params).fetchall()
    finally:
        connection.close()

    return render_template(
        "attendance_form.html",
        record=None,
        students=students,
        class_options=class_options,
        selected_date=selected_date,
        selected_class=selected_class,
        teacher_unassigned=False,
    )


@attendance_bp.route("/edit/<int:attendance_id>", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def edit_attendance(attendance_id):
    user = g.user
    connection = get_db()
    try:
        record = connection.execute("""
            SELECT attendance.*, students.roll_number, students.name AS student_name,
                   students.class_name
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            WHERE attendance.id = ?
        """, (attendance_id,)).fetchone()

        if record is None:
            flash("Attendance record not found.", "error")
            return redirect(url_for("attendance.list_attendance"))

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            if teacher is None or not can_teacher_access_student(
                connection, teacher["id"], record["student_id"]
            ):
                abort(
                    403,
                    description="You are not authorized to edit this attendance record."
                )

        if request.method == "POST":
            attendance_date = request.form.get("attendance_date", "").strip()
            status = request.form.get("status", "").strip()

            if not _is_valid_date(attendance_date):
                flash("Please enter a valid date (YYYY-MM-DD).", "error")
            elif status not in VALID_STATUSES:
                flash("Please select Present, Absent, or Late.", "error")
            else:
                try:
                    connection.execute("""
                        UPDATE attendance
                        SET attendance_date = ?, status = ?
                        WHERE id = ?
                    """, (attendance_date, status, attendance_id))
                    connection.commit()
                    flash("Attendance updated successfully.", "success")
                    return redirect(url_for("attendance.list_attendance"))
                except sqlite3.IntegrityError:
                    flash(
                        "Attendance already exists for this student on that date.",
                        "error"
                    )

        return render_template(
            "attendance_form.html",
            record=record,
            students=[],
            class_options=[],
            selected_date=record["attendance_date"],
            selected_class=record["class_name"],
            teacher_unassigned=False,
        )
    finally:
        connection.close()


@attendance_bp.route("/delete/<int:attendance_id>", methods=["POST"])
@roles_required(ROLE_ADMIN)
def delete_attendance(attendance_id):
    connection = get_db()
    try:
        cursor = connection.execute(
            "DELETE FROM attendance WHERE id = ?", (attendance_id,)
        )
        connection.commit()
        if cursor.rowcount:
            flash("Attendance record deleted successfully.", "success")
        else:
            flash("Attendance record not found.", "error")
    finally:
        connection.close()
    return redirect(url_for("attendance.list_attendance"))
