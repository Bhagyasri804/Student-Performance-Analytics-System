import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app
)

from auth_utils import ROLE_ADMIN, ROLE_TEACHER, roles_required
from database import get_connection

students_bp = Blueprint("students", __name__, url_prefix="/students")


def get_db():
    return get_connection(current_app.config["DATABASE"])


@students_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_students():
    search = request.args.get("search", "").strip()

    connection = get_db()

    try:
        students = connection.execute("""
            SELECT * FROM students
            WHERE name LIKE ?
               OR roll_number LIKE ?
               OR class_name LIKE ?
            ORDER BY name COLLATE NOCASE
        """, (
            f"%{search}%",
            f"%{search}%",
            f"%{search}%"
        )).fetchall()

    finally:
        connection.close()

    return render_template(
        "students.html",
        students=students,
        search=search
    )


@students_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def add_student():
    if request.method == "POST":
        roll_number = request.form.get("roll_number", "").strip()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip() or None
        class_name = request.form.get("class_name", "").strip()

        if not roll_number or not name or not class_name:
            flash("Please fill in all required fields.", "error")
            return render_template("student_form.html", student=None)

        if email and ("@" not in email or "." not in email.split("@")[-1]):
            flash("Please enter a valid email address.", "error")
            return render_template("student_form.html", student=None)

        connection = get_db()

        try:
            connection.execute("""
                INSERT INTO students
                (roll_number, name, email, class_name)
                VALUES (?, ?, ?, ?)
            """, (roll_number, name, email, class_name))

            connection.commit()
            flash("Student registered successfully.", "success")
            return redirect(url_for("students.list_students"))

        except sqlite3.IntegrityError:
            flash(
                "Roll number or email already exists.",
                "error"
            )

        finally:
            connection.close()

    return render_template("student_form.html", student=None)


@students_bp.route("/edit/<int:student_id>", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def edit_student(student_id):
    connection = get_db()

    try:
        student = connection.execute(
            "SELECT * FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if student is None:
            flash("Student not found.", "error")
            return redirect(url_for("students.list_students"))

        if request.method == "POST":
            roll_number = request.form.get("roll_number", "").strip()
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip() or None
            class_name = request.form.get("class_name", "").strip()

            if not roll_number or not name or not class_name:
                flash("Please fill in all required fields.", "error")
                return render_template(
                    "student_form.html",
                    student=student
                )

            if email and ("@" not in email or "." not in email.split("@")[-1]):
                flash("Please enter a valid email address.", "error")
                return render_template(
                    "student_form.html",
                    student=student
                )

            connection.execute("""
                UPDATE students
                SET roll_number = ?,
                    name = ?,
                    email = ?,
                    class_name = ?
                WHERE id = ?
            """, (
                roll_number,
                name,
                email,
                class_name,
                student_id
            ))

            connection.commit()
            flash("Student details updated successfully.", "success")
            return redirect(url_for("students.list_students"))

        return render_template(
            "student_form.html",
            student=student
        )

    except sqlite3.IntegrityError:
        flash(
            "Roll number or email already exists.",
            "error"
        )

        student = connection.execute(
            "SELECT * FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        return render_template(
            "student_form.html",
            student=student
        )

    finally:
        connection.close()


@students_bp.route("/delete/<int:student_id>", methods=["POST"])
@roles_required(ROLE_ADMIN)
def delete_student(student_id):
    connection = get_db()

    try:
        cursor = connection.execute(
            "DELETE FROM students WHERE id = ?",
            (student_id,)
        )

        connection.commit()

        if cursor.rowcount:
            flash("Student deleted successfully.", "success")
        else:
            flash("Student not found.", "error")

    finally:
        connection.close()

    return redirect(url_for("students.list_students"))
