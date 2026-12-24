import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app, g, abort
)

from analytics.admin_analytics import get_student_detail_analytics
from auth_utils import (
    ROLE_ADMIN, ROLE_TEACHER, can_teacher_access_student,
    get_teacher_scope, roles_required
)
from database import get_connection

students_bp = Blueprint("students", __name__, url_prefix="/students")


def get_db():
    return get_connection(current_app.config["DATABASE"])


@students_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_students():
    search = request.args.get("search", "").strip()
    class_filter = request.args.get("class_name", "").strip()
    user = g.user

    connection = get_db()
    try:
        where = ["(name LIKE ? OR roll_number LIKE ? OR class_name LIKE ?)"]
        params = [f"%{search}%", f"%{search}%", f"%{search}%"]
        class_options = []

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            assigned_classes = scope["classes"]
            class_options = assigned_classes

            if not assigned_classes:
                return render_template(
                    "students.html",
                    students=[],
                    search=search,
                    class_filter=class_filter,
                    class_options=[],
                    teacher_unassigned=True,
                )

            placeholders = ",".join("?" for _ in assigned_classes)
            where.append(f"class_name COLLATE NOCASE IN ({placeholders})")
            params.extend(assigned_classes)
        else:
            class_options = [
                r["class_name"]
                for r in connection.execute(
                    "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
                ).fetchall()
            ]

        if class_filter:
            where.append("class_name = ? COLLATE NOCASE")
            params.append(class_filter)

        students = connection.execute(f"""
            SELECT * FROM students
            WHERE {' AND '.join(where)}
            ORDER BY name COLLATE NOCASE
        """, params).fetchall()

    finally:
        connection.close()

    return render_template(
        "students.html",
        students=students,
        search=search,
        class_filter=class_filter,
        class_options=class_options,
        teacher_unassigned=False,
    )


@students_bp.route("/<int:student_id>")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def student_detail(student_id):
    user = g.user
    connection = get_db()
    subject_ids = None
    try:
        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            if teacher is None or not can_teacher_access_student(
                connection, teacher["id"], student_id
            ):
                abort(
                    403,
                    description="You are not assigned to this student's class."
                )
            subject_ids = scope["subject_ids"]
    finally:
        connection.close()

    detail = get_student_detail_analytics(
        current_app.config["DATABASE"],
        student_id,
        subject_ids=subject_ids,
    )
    if detail is None:
        flash("Student not found.", "error")
        return redirect(url_for("students.list_students"))

    return render_template("student_detail.html", detail=detail)


@students_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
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
@roles_required(ROLE_ADMIN)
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
