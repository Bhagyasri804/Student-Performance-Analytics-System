import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app
)

from auth_utils import ROLE_ADMIN, ROLE_TEACHER, roles_required
from database import get_connection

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

    if not exam_name:
        raise ValueError("Exam name is required.")

    if marks_obtained < 0 or max_marks <= 0:
        raise ValueError("Marks must be non-negative and maximum marks must be positive.")

    if marks_obtained > max_marks:
        raise ValueError("Obtained marks cannot exceed maximum marks.")

    return student_id, subject_id, exam_name, marks_obtained, max_marks


def get_form_options(connection):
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
    connection = get_db()

    try:
        marks = connection.execute("""
            SELECT marks.*,
                   students.name AS student_name,
                   students.roll_number,
                   subjects.subject_name,
                   subjects.subject_code
            FROM marks
            JOIN students ON students.id = marks.student_id
            JOIN subjects ON subjects.id = marks.subject_id
            WHERE students.name LIKE ?
               OR students.roll_number LIKE ?
               OR subjects.subject_name LIKE ?
               OR subjects.subject_code LIKE ?
               OR marks.exam_name LIKE ?
            ORDER BY students.name COLLATE NOCASE,
                     subjects.subject_name COLLATE NOCASE
        """, tuple([f"%{search}%"] * 5)).fetchall()
    finally:
        connection.close()

    return render_template("marks.html", marks=marks, search=search)


@marks_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def add_mark():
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
                    raise ValueError("Please select a valid student and subject.")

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
                flash("Marks already exist for this student, subject and exam.", "error")

        students, subjects = get_form_options(connection)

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
    connection = get_db()

    try:
        mark = connection.execute(
            "SELECT * FROM marks WHERE id = ?", (mark_id,)
        ).fetchone()

        if mark is None:
            flash("Marks record not found.", "error")
            return redirect(url_for("marks.list_marks"))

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
                    raise ValueError("Please select a valid student and subject.")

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
                flash("Marks already exist for this student, subject and exam.", "error")

        mark = connection.execute(
            "SELECT * FROM marks WHERE id = ?", (mark_id,)
        ).fetchone()

        students, subjects = get_form_options(connection)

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
