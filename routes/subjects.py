import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app
)

from auth_utils import ROLE_ADMIN, ROLE_TEACHER, roles_required
from database import get_connection

subjects_bp = Blueprint("subjects", __name__, url_prefix="/subjects")


def get_db():
    return get_connection(current_app.config["DATABASE"])


@subjects_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_subjects():
    search = request.args.get("search", "").strip()
    connection = get_db()

    try:
        subjects = connection.execute("""
            SELECT * FROM subjects
            WHERE subject_name LIKE ? OR subject_code LIKE ?
            ORDER BY subject_name COLLATE NOCASE
        """, (f"%{search}%", f"%{search}%")).fetchall()
    finally:
        connection.close()

    return render_template(
        "subjects.html",
        subjects=subjects,
        search=search
    )


@subjects_bp.route("/add", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def add_subject():
    if request.method == "POST":
        subject_code = request.form.get("subject_code", "").strip()
        subject_name = request.form.get("subject_name", "").strip()

        if not subject_code or not subject_name:
            flash("Please fill in all required fields.", "error")
            return render_template("subject_form.html", subject=None)

        connection = get_db()

        try:
            connection.execute("""
                INSERT INTO subjects (subject_code, subject_name)
                VALUES (?, ?)
            """, (subject_code, subject_name))

            connection.commit()
            flash("Subject added successfully.", "success")
            return redirect(url_for("subjects.list_subjects"))

        except sqlite3.IntegrityError:
            flash("Subject code already exists.", "error")

        finally:
            connection.close()

    return render_template("subject_form.html", subject=None)


@subjects_bp.route("/edit/<int:subject_id>", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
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
            subject_code = request.form.get("subject_code", "").strip()
            subject_name = request.form.get("subject_name", "").strip()

            if not subject_code or not subject_name:
                flash("Please fill in all required fields.", "error")
                return render_template("subject_form.html", subject=subject)

            connection.execute("""
                UPDATE subjects
                SET subject_code = ?, subject_name = ?
                WHERE id = ?
            """, (subject_code, subject_name, subject_id))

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
        return render_template("subject_form.html", subject=subject)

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
