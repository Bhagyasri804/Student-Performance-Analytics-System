import math
import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app, g, abort
)

from analytics.mark_filters import ALLOWED_RESULTS, RESULT_OPTIONS, filter_marks
from analytics.mark_sorting import sort_marks, parse_subject_id, MARK_SORT_OPTIONS, MARK_SORT_KEYS
from analytics.grading import (
    calculate_grade, calculate_percentage, grade_badge_class,
    mark_highest_marks,
)
from auth_utils import (
    ROLE_ADMIN, ROLE_TEACHER,
    can_teacher_access_mark,
    can_teacher_access_student,
    can_teacher_access_subject,
    get_teacher_scope,
    roles_required,
)
from database import get_connection
from search_utils import contains_pattern

marks_bp = Blueprint("marks", __name__, url_prefix="/marks")


def get_db():
    return get_connection(current_app.config["DATABASE"])


def get_form_data():
    try:
        student_id = int(request.form.get("student_id", ""))
        subject_id = int(request.form.get("subject_id", ""))
        exam_name = request.form.get("exam_name", "").strip()
        marks_obtained = float(request.form.get("marks_obtained", ""))
        max_marks = float(request.form.get("max_marks", ""))
    except (ValueError, TypeError):
        raise ValueError("Please enter valid student, subject and marks.")

    if not (1 <= student_id <= 2**63 - 1 and 1 <= subject_id <= 2**63 - 1):
        raise ValueError("Please select a valid student and subject.")

    if not exam_name:
        raise ValueError("Exam name is required.")
    if len(exam_name) > 150:
        raise ValueError("Exam name must be at most 150 characters.")

    if not math.isfinite(marks_obtained) or not math.isfinite(max_marks):
        raise ValueError("Marks must be finite numbers.")

    if marks_obtained < 0 or max_marks <= 0:
        raise ValueError(
            "Marks must be non-negative and maximum marks must be positive."
        )

    if marks_obtained > max_marks:
        raise ValueError("Obtained marks cannot exceed maximum marks.")

    return student_id, subject_id, exam_name, marks_obtained, max_marks


def get_form_options(connection, user):
    if user["role"] == ROLE_TEACHER:
        scope = get_teacher_scope(connection, user)
        classes = scope["classes"]
        subject_ids = scope["subject_ids"]

        if classes:
            c_ph = ",".join("?" for _ in classes)
            students = connection.execute(f"""
                SELECT id, roll_number, name, class_name
                FROM students
                WHERE class_name COLLATE NOCASE IN ({c_ph})
                ORDER BY name COLLATE NOCASE
            """, classes).fetchall()
        else:
            students = []

        if subject_ids:
            s_ph = ",".join("?" for _ in subject_ids)
            subjects = connection.execute(f"""
                SELECT id, subject_code, subject_name
                FROM subjects
                WHERE id IN ({s_ph})
                ORDER BY subject_name COLLATE NOCASE
            """, subject_ids).fetchall()
        else:
            subjects = []

        return students, subjects

    students = connection.execute("""
        SELECT id, roll_number, name, class_name
        FROM students ORDER BY name COLLATE NOCASE
    """).fetchall()

    subjects = connection.execute("""
        SELECT id, subject_code, subject_name
        FROM subjects ORDER BY subject_name COLLATE NOCASE
    """).fetchall()

    return students, subjects


@marks_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_marks():
    search = request.args.get("search", "").strip()
    class_filter = request.args.get("class_name", "").strip()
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
    user = g.user
    connection = get_db()

    try:
        where = [
            """(students.name LIKE ? ESCAPE '\\'
                OR students.roll_number LIKE ? ESCAPE '\\'
                OR subjects.subject_name LIKE ? ESCAPE '\\'
                OR subjects.subject_code LIKE ? ESCAPE '\\'
                OR marks.exam_name LIKE ? ESCAPE '\\')"""
        ]
        params = [contains_pattern(search)] * 5

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            classes = scope["classes"]
            subject_ids = scope["subject_ids"]
            class_options = classes

            if subject_ids:
                s_ph = ",".join("?" for _ in subject_ids)
                subject_options = connection.execute(f"""
                    SELECT id, subject_code, subject_name
                    FROM subjects WHERE id IN ({s_ph})
                    ORDER BY subject_name COLLATE NOCASE
                """, subject_ids).fetchall()
            else:
                subject_options = []

            if not classes or not subject_ids:
                return render_template(
                    "marks.html",
                    marks=[],
                    search=search,
                    class_filter=class_filter,
                    subject_filter=subject_filter,
                    exam_filter=exam_filter,
                    result_filter=result_filter,
                    result_options=RESULT_OPTIONS,
                    sort=sort,
                    sort_options=MARK_SORT_OPTIONS,
                    class_options=class_options,
                    subject_options=subject_options,
                    exam_options=[],
                    teacher_unassigned=True,
                )

            c_ph = ",".join("?" for _ in classes)
            s_ph = ",".join("?" for _ in subject_ids)
            where.append(f"students.class_name COLLATE NOCASE IN ({c_ph})")
            params.extend(classes)
            where.append(f"marks.subject_id IN ({s_ph})")
            params.extend(subject_ids)

            exam_options = [
                r["exam_name"]
                for r in connection.execute(f"""
                    SELECT DISTINCT marks.exam_name
                    FROM marks
                    JOIN students ON students.id = marks.student_id
                    WHERE students.class_name COLLATE NOCASE IN ({c_ph})
                      AND marks.subject_id IN ({s_ph})
                    ORDER BY marks.exam_name COLLATE NOCASE
                """, [*classes, *subject_ids]).fetchall()
            ]
        else:
            class_options = [
                r["class_name"]
                for r in connection.execute(
                    "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
                ).fetchall()
            ]
            subject_options = connection.execute(
                "SELECT id, subject_code, subject_name FROM subjects ORDER BY subject_name COLLATE NOCASE"
            ).fetchall()
            exam_options = [
                r["exam_name"]
                for r in connection.execute(
                    "SELECT DISTINCT exam_name FROM marks ORDER BY exam_name COLLATE NOCASE"
                ).fetchall()
            ]

        if class_filter:
            where.append("students.class_name = ? COLLATE NOCASE")
            params.append(class_filter)

        if subject_id is not None:
            where.append("marks.subject_id = ?")
            params.append(subject_id)

        if exam_filter:
            where.append("marks.exam_name = ? COLLATE NOCASE")
            params.append(exam_filter)

        rows = connection.execute(f"""
            SELECT marks.*,
                   students.name AS student_name,
                   students.roll_number,
                   students.class_name,
                   subjects.subject_name,
                   subjects.subject_code
            FROM marks
            JOIN students ON students.id = marks.student_id
            JOIN subjects ON subjects.id = marks.subject_id
            WHERE {' AND '.join(where)}
            ORDER BY students.name COLLATE NOCASE,
                     subjects.subject_name COLLATE NOCASE,
                     marks.exam_name COLLATE NOCASE
        """, params).fetchall()

        marks = []
        for row in rows:
            item = dict(row)
            pct = calculate_percentage(item["marks_obtained"], item["max_marks"])
            grade = calculate_grade(pct)
            item["percentage"] = pct
            item["grade"] = grade
            item["grade_badge"] = grade_badge_class(grade)
            marks.append(item)

        mark_highest_marks(marks, group_key="subject_id")
        marks = sort_marks(filter_marks(marks, result_filter), sort)
    finally:
        connection.close()

    return render_template(
        "marks.html",
        marks=marks,
        search=search,
        class_filter=class_filter,
        subject_filter=subject_filter,
        exam_filter=exam_filter,
        class_options=class_options,
        subject_options=subject_options,
        exam_options=exam_options,
        result_filter=result_filter,
        result_options=RESULT_OPTIONS,
        sort=sort,
        sort_options=MARK_SORT_OPTIONS,
        teacher_unassigned=False,
    )


@marks_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def add_mark():
    user = g.user
    connection = get_db()

    try:
        if request.method == "POST":
            try:
                data = get_form_data()

                student_exists = connection.execute(
                    "SELECT id FROM students WHERE id = ?", (data[0],)
                ).fetchone()

                subject_exists = connection.execute(
                    "SELECT id FROM subjects WHERE id = ?", (data[1],)
                ).fetchone()

                if not student_exists or not subject_exists:
                    raise ValueError(
                        "Please select a valid student and subject."
                    )

                if user["role"] == ROLE_TEACHER:
                    scope = get_teacher_scope(connection, user)
                    teacher = scope["teacher"]
                    if (
                        teacher is None
                        or not can_teacher_access_student(
                            connection, teacher["id"], data[0]
                        )
                        or not can_teacher_access_subject(
                            connection, teacher["id"], data[1]
                        )
                    ):
                        abort(
                            403,
                            description=(
                                "You are only authorized to enter marks for "
                                "your assigned students and subjects."
                            )
                        )

                connection.execute("""
                    INSERT INTO marks
                    (student_id, subject_id, exam_name,
                     marks_obtained, max_marks)
                    VALUES (?, ?, ?, ?, ?)
                """, data)

                connection.commit()
                flash("Marks entry added successfully.", "success")
                return redirect(url_for("marks.list_marks"))

            except ValueError as error:
                flash(str(error), "error")

            except sqlite3.IntegrityError:
                flash(
                    "Marks already exist for this student, subject and exam.",
                    "error"
                )

        students, subjects = get_form_options(connection, user)

        return render_template(
            "mark_form.html",
            mark=None,
            students=students,
            subjects=subjects
        )
    finally:
        connection.close()


@marks_bp.route("/edit/<int:mark_id>", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def edit_mark(mark_id):
    user = g.user
    connection = get_db()

    try:
        mark = connection.execute(
            "SELECT * FROM marks WHERE id = ?", (mark_id,)
        ).fetchone()

        if mark is None:
            flash("Marks record not found.", "error")
            return redirect(url_for("marks.list_marks"))

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            if teacher is None or not can_teacher_access_mark(
                connection, teacher["id"], mark_id
            ):
                abort(
                    403,
                    description=(
                        "You are not authorized to edit this marks record."
                    )
                )

        if request.method == "POST":
            try:
                data = get_form_data()

                student_exists = connection.execute(
                    "SELECT id FROM students WHERE id = ?", (data[0],)
                ).fetchone()

                subject_exists = connection.execute(
                    "SELECT id FROM subjects WHERE id = ?", (data[1],)
                ).fetchone()

                if not student_exists or not subject_exists:
                    raise ValueError(
                        "Please select a valid student and subject."
                    )

                if user["role"] == ROLE_TEACHER:
                    if (
                        not can_teacher_access_student(
                            connection, teacher["id"], data[0]
                        )
                        or not can_teacher_access_subject(
                            connection, teacher["id"], data[1]
                        )
                    ):
                        abort(
                            403,
                            description=(
                                "You are only authorized to assign marks to "
                                "your assigned students and subjects."
                            )
                        )

                connection.execute("""
                    UPDATE marks
                    SET student_id = ?,
                        subject_id = ?,
                        exam_name = ?,
                        marks_obtained = ?,
                        max_marks = ?
                    WHERE id = ?
                """, (*data, mark_id))

                connection.commit()
                flash("Marks updated successfully.", "success")
                return redirect(url_for("marks.list_marks"))

            except ValueError as error:
                flash(str(error), "error")

            except sqlite3.IntegrityError:
                flash(
                    "Marks already exist for this student, subject and exam.",
                    "error"
                )

        mark = connection.execute(
            "SELECT * FROM marks WHERE id = ?", (mark_id,)
        ).fetchone()

        students, subjects = get_form_options(connection, user)

        return render_template(
            "mark_form.html",
            mark=mark,
            students=students,
            subjects=subjects
        )
    finally:
        connection.close()


@marks_bp.route("/delete/<int:mark_id>", methods=["POST"])
@roles_required(ROLE_ADMIN)
def delete_mark(mark_id):
    connection = get_db()

    try:
        cursor = connection.execute(
            "DELETE FROM marks WHERE id = ?", (mark_id,)
        )
        connection.commit()

        if cursor.rowcount:
            flash("Marks record deleted successfully.", "success")
        else:
            flash("Marks record not found.", "error")
    finally:
        connection.close()

    return redirect(url_for("marks.list_marks"))
