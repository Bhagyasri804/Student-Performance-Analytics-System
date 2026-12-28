import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app, g, abort
)

from analytics.admin_analytics import get_subject_detail_analytics
from auth_utils import (
    ROLE_ADMIN, ROLE_TEACHER, can_teacher_access_subject,
    get_teacher_scope, roles_required
)
from database import get_connection
from search_utils import contains_pattern
from record_validation import subject_form_values, submitted_values

subjects_bp = Blueprint("subjects", __name__, url_prefix="/subjects")


def get_db():
    return get_connection(current_app.config["DATABASE"])


@subjects_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_subjects():
    search = request.args.get("search", "").strip()
    user = g.user
    connection = get_db()

    try:
        where = ["(subject_name LIKE ? ESCAPE '\\' OR subject_code LIKE ? ESCAPE '\\')"]
        params = [contains_pattern(search), contains_pattern(search)]

        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            subject_ids = scope["subject_ids"]
            if not subject_ids:
                return render_template(
                    "subjects.html",
                    subjects=[],
                    search=search,
                    teacher_unassigned=True,
                )
            placeholders = ",".join("?" for _ in subject_ids)
            where.append(f"id IN ({placeholders})")
            params.extend(subject_ids)

        subjects = connection.execute(f"""
            SELECT * FROM subjects
            WHERE {' AND '.join(where)}
            ORDER BY subject_name COLLATE NOCASE
        """, params).fetchall()
    finally:
        connection.close()

    return render_template(
        "subjects.html",
        subjects=subjects,
        search=search,
        teacher_unassigned=False,
    )


@subjects_bp.route("/<int:subject_id>")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def subject_detail(subject_id):
    user = g.user
    classes = None
    connection = get_db()
    try:
        if user["role"] == ROLE_TEACHER:
            scope = get_teacher_scope(connection, user)
            teacher = scope["teacher"]
            if teacher is None or not can_teacher_access_subject(
                connection, teacher["id"], subject_id
            ):
                abort(
                    403,
                    description="You are not assigned to this subject."
                )
            classes = scope["classes"]
    finally:
        connection.close()

    detail = get_subject_detail_analytics(
        current_app.config["DATABASE"],
        subject_id,
        classes=classes,
    )
    if detail is None:
        flash("Subject not found.", "error")
        return redirect(url_for("subjects.list_subjects"))

    return render_template("subject_detail.html", detail=detail)


@subjects_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def add_subject():
    if request.method == "POST":
        form_data = submitted_values(request.form, ("subject_code", "subject_name"))
        try:
            values = subject_form_values(request.form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("subject_form.html", subject=None, form_data=form_data), 400

        connection = get_db()

        try:
            connection.execute("""
                INSERT INTO subjects (subject_code, subject_name)
                VALUES (?, ?)
            """, (values["subject_code"], values["subject_name"]))

            connection.commit()
            flash("Subject added successfully.", "success")
            return redirect(url_for("subjects.list_subjects"))

        except sqlite3.IntegrityError:
            flash("Subject code already exists.", "error")
            return render_template("subject_form.html", subject=None, form_data=form_data), 409

        finally:
            connection.close()

    return render_template("subject_form.html", subject=None)


@subjects_bp.route("/edit/<int:subject_id>", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def edit_subject(subject_id):
    connection = get_db()

    try:
        subject = connection.execute(
            "SELECT * FROM subjects WHERE id = ?",
            (subject_id,)
        ).fetchone()

        if subject is None:
            flash("Subject not found.", "error")
            return redirect(url_for("subjects.list_subjects"))

        if request.method == "POST":
            form_data = submitted_values(request.form, ("subject_code", "subject_name"))
            try:
                values = subject_form_values(request.form)
            except ValueError as error:
                flash(str(error), "error")
                return render_template("subject_form.html", subject=subject, form_data=form_data), 400

            connection.execute("""
                UPDATE subjects
                SET subject_code = ?, subject_name = ?
                WHERE id = ?
            """, (values["subject_code"], values["subject_name"], subject_id))

            connection.commit()
            flash("Subject updated successfully.", "success")
            return redirect(url_for("subjects.list_subjects"))

        return render_template("subject_form.html", subject=subject)

    except sqlite3.IntegrityError:
        flash("Subject code already exists.", "error")
        subject = connection.execute(
            "SELECT * FROM subjects WHERE id = ?",
            (subject_id,)
        ).fetchone()
        return render_template("subject_form.html", subject=subject, form_data=form_data), 409

    finally:
        connection.close()


@subjects_bp.route("/delete/<int:subject_id>", methods=["POST"])
@roles_required(ROLE_ADMIN)
def delete_subject(subject_id):
    connection = get_db()

    try:
        subject = connection.execute(
            "SELECT id FROM subjects WHERE id = ?",
            (subject_id,)
        ).fetchone()

        if subject is None:
            flash("Subject not found.", "error")
            return redirect(url_for("subjects.list_subjects"))

        marks_count = connection.execute(
            "SELECT COUNT(*) FROM marks WHERE subject_id = ?",
            (subject_id,)
        ).fetchone()[0]

        if marks_count:
            flash(
                "This subject has recorded marks and cannot be deleted.",
                "error"
            )
        else:
            connection.execute(
                "DELETE FROM subjects WHERE id = ?",
                (subject_id,)
            )
            connection.commit()
            flash("Subject deleted successfully.", "success")

    finally:
        connection.close()

    return redirect(url_for("subjects.list_subjects"))
