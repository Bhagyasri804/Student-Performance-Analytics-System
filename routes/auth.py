import re
import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, current_app, g, session
)
from werkzeug.security import check_password_hash, generate_password_hash

from auth_utils import (
    ROLE_ADMIN, get_dashboard_url, is_safe_redirect_url,
    login_required, login_user, logout_user
)
from database import get_connection

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

ALLOWED_ROLES = ("Admin", "Teacher", "Student")
PUBLIC_ROLES = ("Teacher", "Student")

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
)
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,49}$")
UPPERCASE_PATTERN = re.compile(r"[A-Z]")
LOWERCASE_PATTERN = re.compile(r"[a-z]")
DIGIT_PATTERN = re.compile(r"\d")
SPECIAL_CHAR_PATTERN = re.compile(r"[^A-Za-z0-9\s]")


def get_db():
    return get_connection(current_app.config["DATABASE"])


def get_current_admin(connection):
    user_id = session.get("user_id")
    if not user_id:
        return None

    return connection.execute("""
        SELECT id, username, role
        FROM users
        WHERE id = ? AND role = ?
    """, (user_id, ROLE_ADMIN)).fetchone()


def get_available_students(connection):
    return connection.execute("""
        SELECT students.id,
               students.roll_number,
               students.name,
               students.class_name
        FROM students
        LEFT JOIN users ON users.student_id = students.id
        WHERE users.id IS NULL
        ORDER BY students.name COLLATE NOCASE,
                 students.roll_number COLLATE NOCASE
    """).fetchall()


def _is_valid_full_name(full_name):
    if not (2 <= len(full_name) <= 100):
        return False
    if not any(ch.isalpha() for ch in full_name):
        return False
    return all(ch.isalpha() or ch in " .'-" for ch in full_name)


def validate_registration_form(form, is_admin):
    full_name = form.get("full_name", "").strip()
    email = form.get("email", "").strip().lower()
    username = form.get("username", "").strip()
    password = form.get("password", "")
    confirm_password = form.get("confirm_password", "")
    role = form.get("role", "").strip()
    student_id_raw = form.get("student_id", "").strip()

    form_data = {
        "full_name": full_name,
        "email": email,
        "username": username,
        "role": role,
        "student_id": student_id_raw,
    }
    errors = {}

    if role == ROLE_ADMIN and not is_admin:
        errors["role"] = (
            "Only an existing authorized Admin can create Admin accounts."
        )
        form_data["role"] = ""
        return None, form_data, errors, 403

    if not full_name:
        errors["full_name"] = "Full name is required."
    elif not _is_valid_full_name(full_name):
        errors["full_name"] = (
            "Full name must be 2–100 characters and contain only letters, "
            "spaces, periods, hyphens, or apostrophes."
        )

    if not email:
        errors["email"] = "Email address is required."
    elif len(email) > 150 or not EMAIL_PATTERN.fullmatch(email):
        errors["email"] = "Please enter a valid email address."

    if not username:
        errors["username"] = "Username is required."
    elif not USERNAME_PATTERN.fullmatch(username):
        errors["username"] = (
            "Username must be 3–50 characters, start with a letter or number, "
            "and contain only letters, numbers, dots, underscores, or hyphens."
        )

    if not password:
        errors["password"] = "Password is required."
    elif not password.strip():
        errors["password"] = "Password cannot consist only of spaces."
    elif len(password) < 8 or len(password) > 128:
        errors["password"] = "Password must be between 8 and 128 characters."
    elif not (
        UPPERCASE_PATTERN.search(password)
        and LOWERCASE_PATTERN.search(password)
        and DIGIT_PATTERN.search(password)
        and SPECIAL_CHAR_PATTERN.search(password)
    ):
        errors["password"] = (
            "Password must include at least one uppercase letter, one "
            "lowercase letter, one number, and one special character."
        )

    if not confirm_password:
        errors["confirm_password"] = "Please confirm your password."
    elif password != confirm_password:
        errors["confirm_password"] = "Passwords do not match."

    if not role:
        errors["role"] = "Please select a role."
    elif role not in ALLOWED_ROLES:
        allowed_label = (
            "Admin, Teacher, or Student"
            if is_admin
            else "Teacher or Student"
        )
        errors["role"] = f"Please select a valid role ({allowed_label})."

    student_id = None
    if role == "Student":
        if not student_id_raw:
            errors["student_id"] = (
                "Please select an existing student record to link this account."
            )
        else:
            try:
                student_id = int(student_id_raw)
                if student_id <= 0:
                    raise ValueError
            except ValueError:
                errors["student_id"] = "Please select a valid student record."
                student_id = None

    cleaned_data = {
        "full_name": full_name,
        "email": email,
        "username": username,
        "password": password,
        "role": role,
        "student_id": student_id,
    }
    return cleaned_data, form_data, errors, 400 if errors else 200


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user") is not None:
        return redirect(get_dashboard_url(g.user["role"]))

    next_url = (
        request.form.get("next", "").strip()
        or request.args.get("next", "").strip()
    )
    if not is_safe_redirect_url(next_url):
        next_url = ""

    identifier = ""
    errors = {}

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier:
            errors["identifier"] = "Username or email address is required."
        elif len(identifier) > 150:
            errors["identifier"] = "Username or email address must be at most 150 characters."
        if not password:
            errors["password"] = "Password is required."
        elif len(password) > 128:
            errors["password"] = "Password must be at most 128 characters."

        if errors:
            flash("Please check your username/email and password.", "error")
            return render_template(
                "login.html",
                identifier=identifier,
                errors=errors,
                next_url=next_url
            ), 400

        connection = get_db()
        try:
            user = connection.execute("""
                SELECT id, full_name, email, username,
                       password_hash, role, student_id
                FROM users
                WHERE username = ? COLLATE NOCASE
                   OR email = ? COLLATE NOCASE
                LIMIT 1
            """, (identifier, identifier.lower())).fetchone()
        finally:
            connection.close()

        if user is None or not check_password_hash(
            user["password_hash"], password
        ):
            flash("Invalid username/email or password.", "error")
            return render_template(
                "login.html",
                identifier=identifier,
                errors={},
                next_url=next_url
            ), 401

        login_user(user)
        flash(
            f"Welcome back, {user['full_name']}!",
            "success"
        )

        if next_url and not next_url.startswith(("/auth/login", "/auth/logout")):
            return redirect(next_url)

        return redirect(get_dashboard_url(user["role"]))

    return render_template(
        "login.html",
        identifier=identifier,
        errors=errors,
        next_url=next_url
    )


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out successfully.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    connection = get_db()

    try:
        is_admin = get_current_admin(connection) is not None
        form_data = {}
        errors = {}

        if request.method == "POST":
            cleaned_data, form_data, errors, status_code = (
                validate_registration_form(request.form, is_admin)
            )

            if status_code == 403:
                flash(errors["role"], "error")
                return render_template(
                    "register.html",
                    form_data=form_data,
                    errors=errors,
                    students=get_available_students(connection),
                    is_admin=is_admin
                ), 403

            if errors:
                flash(
                    "Please correct the highlighted errors and try again.",
                    "error"
                )
                return render_template(
                    "register.html",
                    form_data=form_data,
                    errors=errors,
                    students=get_available_students(connection),
                    is_admin=is_admin
                ), 400

            duplicate_email = connection.execute(
                "SELECT id FROM users WHERE email = ? COLLATE NOCASE",
                (cleaned_data["email"],)
            ).fetchone()
            if duplicate_email:
                errors["email"] = (
                    "An account with this email address already exists."
                )

            duplicate_username = connection.execute(
                "SELECT id FROM users WHERE username = ? COLLATE NOCASE",
                (cleaned_data["username"],)
            ).fetchone()
            if duplicate_username:
                errors["username"] = "This username is already taken."

            if cleaned_data["role"] == "Student":
                student_row = connection.execute(
                    "SELECT id FROM students WHERE id = ?",
                    (cleaned_data["student_id"],)
                ).fetchone()

                if student_row is None:
                    errors["student_id"] = (
                        "The selected student record does not exist."
                    )
                    status_code = 400
                else:
                    existing_link = connection.execute(
                        "SELECT id FROM users WHERE student_id = ?",
                        (cleaned_data["student_id"],)
                    ).fetchone()
                    if existing_link:
                        errors["student_id"] = (
                            "This student record is already linked to another "
                            "user account."
                        )
                        status_code = 409

            if errors:
                if status_code == 200:
                    status_code = 409
                flash(
                    next(iter(errors.values()))
                    if len(errors) == 1
                    else "Registration failed. Please fix the errors below.",
                    "error"
                )
                return render_template(
                    "register.html",
                    form_data=form_data,
                    errors=errors,
                    students=get_available_students(connection),
                    is_admin=is_admin
                ), status_code

            password_hash = generate_password_hash(cleaned_data["password"])

            try:
                cursor = connection.execute("""
                    INSERT INTO users
                    (full_name, email, username, password_hash, role, student_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    cleaned_data["full_name"],
                    cleaned_data["email"],
                    cleaned_data["username"],
                    password_hash,
                    cleaned_data["role"],
                    cleaned_data["student_id"],
                ))
                if cleaned_data["role"] == "Teacher":
                    connection.execute("""
                        INSERT INTO teachers (user_id, full_name, email)
                        VALUES (?, ?, ?)
                    """, (
                        cursor.lastrowid,
                        cleaned_data["full_name"],
                        cleaned_data["email"],
                    ))
                connection.commit()

                flash(
                    f"Account registered successfully for "
                    f"'{cleaned_data['username']}' as {cleaned_data['role']}.",
                    "success"
                )
                return redirect(
                    url_for("auth.register" if is_admin else "auth.login")
                )

            except sqlite3.IntegrityError as exc:
                connection.rollback()
                error_text = str(exc).lower()

                if "users.email" in error_text:
                    errors["email"] = (
                        "An account with this email address already exists."
                    )
                elif "users.username" in error_text:
                    errors["username"] = "This username is already taken."
                elif "users.student_id" in error_text:
                    errors["student_id"] = (
                        "This student record is already linked to another "
                        "user account."
                    )
                else:
                    flash(
                        "Unable to register user due to a database constraint.",
                        "error"
                    )
                    return render_template(
                        "register.html",
                        form_data=form_data,
                        errors=errors,
                        students=get_available_students(connection),
                        is_admin=is_admin
                    ), 409

                flash(next(iter(errors.values())), "error")
                return render_template(
                    "register.html",
                    form_data=form_data,
                    errors=errors,
                    students=get_available_students(connection),
                    is_admin=is_admin
                ), 409

        return render_template(
            "register.html",
            form_data=form_data,
            errors=errors,
            students=get_available_students(connection),
            is_admin=is_admin
        )

    finally:
        connection.close()
