from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request, url_for
)

from auth_utils import ROLE_ADMIN, roles_required
from database import get_connection
from search_utils import contains_pattern
from pagination import make_page, PAGE_SIZES

users_bp = Blueprint("users", __name__, url_prefix="/users")


@users_bp.route("/")
@roles_required(ROLE_ADMIN)
def list_users():
    search = request.args.get("search", "").strip()
    role_filter = request.args.get("role", "").strip()

    connection = get_connection(current_app.config["DATABASE"])
    try:
        where = [
            "(users.full_name LIKE ? ESCAPE '\\' OR users.username LIKE ? ESCAPE '\\' OR users.email LIKE ? ESCAPE '\\')"
        ]
        params = [contains_pattern(search)] * 3

        if role_filter in ("Admin", "Teacher", "Student"):
            where.append("users.role = ?")
            params.append(role_filter)

        total = connection.execute(f"SELECT COUNT(*) FROM users WHERE {' AND '.join(where)}", params).fetchone()[0]
        page = make_page(total, request.args.get("page"), request.args.get("page_size"))

        # Never select password_hash!
        users = connection.execute(f"""
            SELECT
                users.id,
                users.full_name,
                users.username,
                users.email,
                users.role,
                users.student_id,
                users.created_at,
                students.roll_number AS student_roll,
                students.name AS student_name,
                teachers.id AS teacher_id,
                teachers.department AS teacher_department
            FROM users
            LEFT JOIN students ON students.id = users.student_id
            LEFT JOIN teachers ON teachers.user_id = users.id
            WHERE {' AND '.join(where)}
            ORDER BY users.role, users.full_name COLLATE NOCASE, users.id
            LIMIT ? OFFSET ?
        """, [*params, page.size, page.offset]).fetchall()
    finally:
        connection.close()

    return render_template(
        "users.html",
        users=users,
        search=search,
        role_filter=role_filter,
        page=page,
        page_sizes=PAGE_SIZES,
    )


@users_bp.route("/delete/<int:user_id>", methods=["POST"])
@roles_required(ROLE_ADMIN)
def delete_user(user_id):
    if g.user["id"] == user_id:
        flash("You cannot delete your own active Admin account.", "error")
        return redirect(url_for("users.list_users"))

    connection = get_connection(current_app.config["DATABASE"])
    try:
        cursor = connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        connection.commit()
        if cursor.rowcount:
            flash("User account deleted successfully.", "success")
        else:
            flash("User account not found.", "error")
    finally:
        connection.close()
    return redirect(url_for("users.list_users"))
