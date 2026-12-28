import sqlite3

from flask import (
    Blueprint, current_app, flash, redirect, render_template, request, url_for
)
from werkzeug.security import generate_password_hash

from auth_utils import (
    ROLE_ADMIN, get_teacher_assigned_classes,
    get_teacher_assigned_subject_ids, roles_required
)
from database import get_connection
from search_utils import contains_pattern
from teacher_directory import attach_assignments, assignment_status, ASSIGNMENT_OPTIONS
from teacher_assignments import validated_subject_ids
from routes.auth import (
    DIGIT_PATTERN, EMAIL_PATTERN, LOWERCASE_PATTERN,
    SPECIAL_CHAR_PATTERN, UPPERCASE_PATTERN, USERNAME_PATTERN,
    _is_valid_full_name
)

teachers_bp = Blueprint("teachers", __name__, url_prefix="/teachers")


def get_db():
    return get_connection(current_app.config["DATABASE"])


@teachers_bp.route("/")
@roles_required(ROLE_ADMIN)
def list_teachers():
    search = request.args.get("search", "").strip()
    connection = get_db()
    try:
        rows = connection.execute("""
            SELECT
                teachers.id,
                teachers.user_id,
                teachers.employee_id,
                teachers.full_name,
                teachers.email,
                teachers.department,
                teachers.created_at,
                users.username,
                (
                    SELECT COUNT(*) FROM teacher_class_assignments tca
                    WHERE tca.teacher_id = teachers.id
                ) AS class_count,
                (
                    SELECT COUNT(*) FROM teacher_subject_assignments tsa
                    WHERE tsa.teacher_id = teachers.id
                ) AS subject_count
            FROM teachers
            LEFT JOIN users ON users.id = teachers.user_id
            WHERE teachers.full_name LIKE ? ESCAPE '\\'
               OR COALESCE(teachers.email, '') LIKE ? ESCAPE '\\'
               OR COALESCE(teachers.employee_id, '') LIKE ? ESCAPE '\\'
               OR COALESCE(teachers.department, '') LIKE ? ESCAPE '\\'
            ORDER BY teachers.full_name COLLATE NOCASE
        """, tuple([contains_pattern(search)] * 4)).fetchall()

        teachers = attach_assignments(connection, rows)
        assignment = request.args.get("assignment", "")
        if assignment not in {key for key, _ in ASSIGNMENT_OPTIONS}:
            assignment = ""
        if assignment:
            teachers = [teacher for teacher in teachers if assignment_status(teacher)[assignment]]
    finally:
        connection.close()

    return render_template("teachers.html", teachers=teachers, search=search,
                           assignment=assignment, assignment_options=ASSIGNMENT_OPTIONS)


@teachers_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def add_teacher():
    form_data = {}
    errors = {}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        username = request.form.get("username", "").strip()
        employee_id = request.form.get("employee_id", "").strip() or None
        department = request.form.get("department", "").strip() or None
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {
            "full_name": full_name,
            "email": email,
            "username": username,
            "employee_id": employee_id or "",
            "department": department or "",
        }

        if not full_name or not _is_valid_full_name(full_name):
            errors["full_name"] = (
                "Full name must be 2–100 characters containing only letters, "
                "spaces, periods, hyphens, or apostrophes."
            )
        if not email or len(email) > 150 or not EMAIL_PATTERN.fullmatch(email):
            errors["email"] = "Please enter a valid email address."
        if not username or not USERNAME_PATTERN.fullmatch(username):
            errors["username"] = (
                "Username must be 3–50 characters, start with a letter or "
                "number, and contain only letters, numbers, dots, underscores, or hyphens."
            )
        if not password or not password.strip() or not (8 <= len(password) <= 128):
            errors["password"] = "Password must be between 8 and 128 characters."
        elif not (
            UPPERCASE_PATTERN.search(password)
            and LOWERCASE_PATTERN.search(password)
            and DIGIT_PATTERN.search(password)
            and SPECIAL_CHAR_PATTERN.search(password)
        ):
            errors["password"] = (
                "Password must include uppercase, lowercase, number, and special character."
            )
        if employee_id and len(employee_id) > 50:
            errors["employee_id"] = "Employee ID must be at most 50 characters."
        if department and len(department) > 100:
            errors["department"] = "Department must be at most 100 characters."
        if password != confirm_password:
            errors["confirm_password"] = "Passwords do not match."

        if errors:
            flash("Please correct the highlighted errors.", "error")
            return render_template(
                "teacher_form.html",
                teacher=None,
                form_data=form_data,
                errors=errors,
            ), 400

        connection = get_db()
        try:
            password_hash = generate_password_hash(password)
            cursor = connection.execute("""
                INSERT INTO users
                (full_name, email, username, password_hash, role, student_id)
                VALUES (?, ?, ?, ?, 'Teacher', NULL)
            """, (full_name, email, username, password_hash))
            user_id = cursor.lastrowid

            connection.execute("""
                INSERT INTO teachers
                (user_id, employee_id, full_name, email, department)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, employee_id, full_name, email, department))

            connection.commit()
            flash(
                f"Teacher account created successfully for '{full_name}'.",
                "success"
            )
            return redirect(url_for("teachers.list_teachers"))
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            msg = str(exc).lower()
            if "username" in msg:
                errors["username"] = "This username is already taken."
            elif "email" in msg:
                errors["email"] = "This email address is already in use."
            elif "employee_id" in msg:
                errors["employee_id"] = "This employee ID is already assigned."
            else:
                flash("Unable to create teacher due to a database constraint.", "error")
                return render_template(
                    "teacher_form.html",
                    teacher=None,
                    form_data=form_data,
                    errors=errors,
                ), 409
            flash(next(iter(errors.values())), "error")
            return render_template(
                "teacher_form.html",
                teacher=None,
                form_data=form_data,
                errors=errors,
            ), 409
        finally:
            connection.close()

    return render_template(
        "teacher_form.html",
        teacher=None,
        form_data=form_data,
        errors=errors,
    )


@teachers_bp.route("/edit/<int:teacher_id>", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def edit_teacher(teacher_id):
    connection = get_db()
    try:
        teacher = connection.execute("""
            SELECT teachers.*, users.username
            FROM teachers
            LEFT JOIN users ON users.id = teachers.user_id
            WHERE teachers.id = ?
        """, (teacher_id,)).fetchone()

        if teacher is None:
            flash("Teacher not found.", "error")
            return redirect(url_for("teachers.list_teachers"))

        errors = {}
        form_data = {
            "full_name": teacher["full_name"],
            "email": teacher["email"] or "",
            "employee_id": teacher["employee_id"] or "",
            "department": teacher["department"] or "",
        }

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower() or None
            employee_id = request.form.get("employee_id", "").strip() or None
            department = request.form.get("department", "").strip() or None

            form_data = {
                "full_name": full_name,
                "email": email or "",
                "employee_id": employee_id or "",
                "department": department or "",
            }

            if not full_name or not _is_valid_full_name(full_name):
                errors["full_name"] = "Please enter a valid full name."
            if teacher["user_id"] and not email:
                errors["email"] = "Email address is required for linked teacher accounts."
            elif email and (len(email) > 150 or not EMAIL_PATTERN.fullmatch(email)):
                errors["email"] = "Please enter a valid email address."

            if employee_id and len(employee_id) > 50:
                errors["employee_id"] = "Employee ID must be at most 50 characters."
            if department and len(department) > 100:
                errors["department"] = "Department must be at most 100 characters."
            if errors:
                flash("Please correct the highlighted errors.", "error")
                return render_template(
                    "teacher_form.html",
                    teacher=teacher,
                    form_data=form_data,
                    errors=errors,
                ), 400

            try:
                connection.execute("""
                    UPDATE teachers
                    SET full_name = ?, email = ?, employee_id = ?, department = ?
                    WHERE id = ?
                """, (full_name, email, employee_id, department, teacher_id))

                if teacher["user_id"] and email:
                    connection.execute("""
                        UPDATE users
                        SET full_name = ?, email = ?
                        WHERE id = ?
                    """, (full_name, email, teacher["user_id"]))
                elif teacher["user_id"]:
                    connection.execute(
                        "UPDATE users SET full_name = ? WHERE id = ?",
                        (full_name, teacher["user_id"])
                    )

                connection.commit()
                flash("Teacher details updated successfully.", "success")
                return redirect(url_for("teachers.list_teachers"))
            except sqlite3.IntegrityError:
                connection.rollback()
                flash(
                    "Email address or employee ID is already in use.",
                    "error"
                )
                return render_template(
                    "teacher_form.html",
                    teacher=teacher,
                    form_data=form_data,
                    errors=errors,
                ), 409

        return render_template(
            "teacher_form.html",
            teacher=teacher,
            form_data=form_data,
            errors=errors,
        )
    finally:
        connection.close()


@teachers_bp.route("/<int:teacher_id>/assignments", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def manage_assignments(teacher_id):
    connection = get_db()
    try:
        teacher = connection.execute(
            "SELECT * FROM teachers WHERE id = ?", (teacher_id,)
        ).fetchone()
        if teacher is None:
            flash("Teacher not found.", "error")
            return redirect(url_for("teachers.list_teachers"))

        if request.method == "POST":
            action = request.form.get("action", "")

            if action == "add_class":
                class_name = (
                    request.form.get("class_name", "").strip()
                    or request.form.get("existing_class", "").strip()
                )
                if not class_name or len(class_name) > 50:
                    flash("Please enter or select a valid class name.", "error")
                else:
                    try:
                        connection.execute("""
                            INSERT INTO teacher_class_assignments (teacher_id, class_name)
                            VALUES (?, ?)
                        """, (teacher_id, class_name))
                        connection.commit()
                        flash(
                            f"Assigned class '{class_name}' to {teacher['full_name']}.",
                            "success"
                        )
                    except sqlite3.IntegrityError:
                        flash(
                            f"Class '{class_name}' is already assigned to this teacher.",
                            "error"
                        )

            elif action == "remove_class":
                class_name = request.form.get("class_name", "").strip()
                connection.execute("""
                    DELETE FROM teacher_class_assignments
                    WHERE teacher_id = ? AND class_name = ? COLLATE NOCASE
                """, (teacher_id, class_name))
                connection.commit()
                flash(f"Removed class '{class_name}'.", "success")

            elif action == "save_subjects":
                raw_ids = request.form.getlist("subject_ids")
                try:
                    valid_ids = validated_subject_ids(connection, raw_ids)
                except ValueError as error:
                    flash(str(error), "error")
                    return redirect(url_for("teachers.manage_assignments", teacher_id=teacher_id))

                connection.execute(
                    "DELETE FROM teacher_subject_assignments WHERE teacher_id = ?",
                    (teacher_id,)
                )
                for sid in valid_ids:
                    connection.execute("""
                        INSERT INTO teacher_subject_assignments (teacher_id, subject_id)
                        VALUES (?, ?)
                    """, (teacher_id, sid))
                connection.commit()
                flash("Subject assignments updated successfully.", "success")

            return redirect(
                url_for("teachers.manage_assignments", teacher_id=teacher_id)
            )

        assigned_classes = get_teacher_assigned_classes(connection, teacher_id)
        assigned_subject_ids = set(
            get_teacher_assigned_subject_ids(connection, teacher_id)
        )
        all_subjects = connection.execute(
            "SELECT * FROM subjects ORDER BY subject_name COLLATE NOCASE"
        ).fetchall()
        existing_classes = [
            r["class_name"]
            for r in connection.execute(
                "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
            ).fetchall()
        ]
    finally:
        connection.close()

    return render_template(
        "teacher_assignments.html",
        teacher=teacher,
        assigned_classes=assigned_classes,
        assigned_subject_ids=assigned_subject_ids,
        all_subjects=all_subjects,
        existing_classes=existing_classes,
    )


@teachers_bp.route("/delete/<int:teacher_id>", methods=["POST"])
@roles_required(ROLE_ADMIN)
def delete_teacher(teacher_id):
    connection = get_db()
    try:
        teacher = connection.execute(
            "SELECT id, user_id, full_name FROM teachers WHERE id = ?",
            (teacher_id,)
        ).fetchone()
        if teacher is None:
            flash("Teacher not found.", "error")
        else:
            connection.execute(
                "DELETE FROM teachers WHERE id = ?", (teacher_id,)
            )
            if teacher["user_id"]:
                connection.execute(
                    "DELETE FROM users WHERE id = ?", (teacher["user_id"],)
                )
            connection.commit()
            flash(
                f"Teacher '{teacher['full_name']}' and assignments deleted.",
                "success"
            )
    finally:
        connection.close()
    return redirect(url_for("teachers.list_teachers"))
