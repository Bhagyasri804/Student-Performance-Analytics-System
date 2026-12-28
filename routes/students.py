import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app, g, abort, jsonify
)

from analytics.admin_analytics import get_student_detail_analytics
from auth_utils import (
    ROLE_ADMIN, ROLE_TEACHER, can_teacher_access_student,
    get_teacher_scope, roles_required
)
from database import get_connection
from search_utils import escape_like as _escape_like
from pagination import make_page, PAGE_SIZES

students_bp = Blueprint("students", __name__, url_prefix="/students")


def get_db():
    return get_connection(current_app.config["DATABASE"])




DEFAULT_STUDENT_ORDER = "name COLLATE NOCASE ASC, roll_number COLLATE NOCASE ASC"
STUDENT_SORT_OPTIONS = {
    "name_asc": "name COLLATE NOCASE ASC, roll_number COLLATE NOCASE ASC",
    "name_desc": "name COLLATE NOCASE DESC, roll_number COLLATE NOCASE ASC",
}


def _build_student_where(
    search="",
    class_filter="",
    allowed_classes=None,
    include_class_search=True,
):
    where = []
    params = []

    if search:
        pattern = f"%{_escape_like(search)}%"
        if include_class_search:
            where.append(
                "(LOWER(name) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(roll_number) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(class_name) LIKE LOWER(?) ESCAPE '\\')"
            )
            params.extend([pattern, pattern, pattern])
        else:
            where.append(
                "(LOWER(name) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(roll_number) LIKE LOWER(?) ESCAPE '\\')"
            )
            params.extend([pattern, pattern])

    if allowed_classes is not None:
        if not allowed_classes:
            return "", [], True
        placeholders = ",".join("?" for _ in allowed_classes)
        where.append(f"class_name COLLATE NOCASE IN ({placeholders})")
        params.extend(allowed_classes)

    if class_filter:
        where.append("class_name = ? COLLATE NOCASE")
        params.append(class_filter)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    return where_sql, params, False


def _count_students(
    connection,
    search="",
    class_filter="",
    allowed_classes=None,
    include_class_search=True,
):
    where_sql, params, is_empty = _build_student_where(
        search=search,
        class_filter=class_filter,
        allowed_classes=allowed_classes,
        include_class_search=include_class_search,
    )
    if is_empty:
        return 0
    return connection.execute(
        f"SELECT COUNT(*) FROM students {where_sql}",
        params,
    ).fetchone()[0]


def _query_students(
    connection,
    search="",
    class_filter="",
    allowed_classes=None,
    include_class_search=True,
    columns="*",
    sort="",
    limit=None,
    offset=0,
):
    where_sql, params, is_empty = _build_student_where(
        search=search,
        class_filter=class_filter,
        allowed_classes=allowed_classes,
        include_class_search=include_class_search,
    )
    if is_empty:
        return []

    limit_sql = ""
    if limit is not None:
        limit_sql = "LIMIT ? OFFSET ?"
        params.extend([int(limit), int(offset)])

    order_by_sql = STUDENT_SORT_OPTIONS.get(sort, DEFAULT_STUDENT_ORDER)

    return connection.execute(f"""
        SELECT {columns} FROM students
        {where_sql}
        ORDER BY {order_by_sql}
        {limit_sql}
    """, params).fetchall()


@students_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_TEACHER)
def list_students():
    search = request.args.get("search", "").strip()
    class_filter = request.args.get("class_name", "").strip()
    raw_sort = request.args.get("sort", "").strip()
    sort = raw_sort if raw_sort in STUDENT_SORT_OPTIONS else ""
    user = g.user

    connection = get_db()
    try:
        allowed_classes = None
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
                    sort=sort,
                    total_count=0,
                    matching_count=0,
                    page=make_page(0),
                    page_sizes=PAGE_SIZES,
                    teacher_unassigned=True,
                )
            allowed_classes = assigned_classes
        else:
            class_options = [
                r["class_name"]
                for r in connection.execute(
                    "SELECT DISTINCT class_name FROM students ORDER BY class_name COLLATE NOCASE"
                ).fetchall()
            ]

        total_count = _count_students(
            connection,
            allowed_classes=allowed_classes,
        )
        if search or class_filter:
            matching_count = _count_students(
                connection,
                search=search,
                class_filter=class_filter,
                allowed_classes=allowed_classes,
                include_class_search=True,
            )
        else:
            matching_count = total_count

        page = make_page(matching_count, request.args.get("page"), request.args.get("page_size"))
        students = _query_students(
            connection,
            search=search,
            class_filter=class_filter,
            allowed_classes=allowed_classes,
            include_class_search=True,
            sort=sort,
            limit=page.size,
            offset=page.offset,
        )

    finally:
        connection.close()

    return render_template(
        "students.html",
        students=students,
        search=search,
        class_filter=class_filter,
        class_options=class_options,
        sort=sort,
        total_count=total_count,
        matching_count=matching_count,
        page=page,
        page_sizes=PAGE_SIZES,
        teacher_unassigned=False,
    )


@students_bp.route("/quick-search")
@roles_required(ROLE_ADMIN)
def quick_search():
    query = request.args.get("q", "").strip()[:100]
    if not query:
        return jsonify({"query": "", "results": []})

    connection = get_db()
    try:
        rows = _query_students(
            connection,
            search=query,
            include_class_search=False,
            columns="id, roll_number, name",
            limit=10,
        )
    finally:
        connection.close()

    results = [
        {
            "id": row["id"],
            "name": row["name"],
            "roll_number": row["roll_number"],
            "url": url_for("students.student_detail", student_id=row["id"]),
        }
        for row in rows
    ]
    return jsonify({"query": query, "results": results})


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
