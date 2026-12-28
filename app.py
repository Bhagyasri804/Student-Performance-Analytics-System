import sqlite3

import click
from flask import Flask, g, jsonify, redirect, render_template, request
from werkzeug.security import generate_password_hash

from analytics.grading import format_percentage, get_grade_legend
from auth_utils import (
    ROLE_ADMIN, generate_csrf_token, get_dashboard_url,
    load_current_user, protect_csrf
)
from config import Config
from database import get_connection, init_db
from database_backup import create_database_backup
from routes.analytics import analytics_bp
from routes.attendance import attendance_bp
from routes.auth import (
    DIGIT_PATTERN, EMAIL_PATTERN, LOWERCASE_PATTERN,
    SPECIAL_CHAR_PATTERN, UPPERCASE_PATTERN, USERNAME_PATTERN,
    _is_valid_full_name, auth_bp
)
from routes.dashboard import dashboard_bp
from routes.marks import marks_bp
from routes.reports import reports_bp
from routes.students import students_bp
from routes.subjects import subjects_bp
from routes.teachers import teachers_bp
from routes.users import users_bp


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE"])
    app.jinja_env.filters["format_percentage"] = format_percentage

    app.before_request(load_current_user)
    app.before_request(protect_csrf)

    @app.after_request
    def prevent_private_caching(response):
        if g.get("user") is not None or request.path.startswith("/auth/"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @app.context_processor
    def inject_auth_context():
        user = g.get("user")
        return {
            "csrf_token": generate_csrf_token,
            "current_user": user,
            "home_url": get_dashboard_url(user["role"]) if user else None,
            "grade_legend": get_grade_legend(),
        }

    app.register_blueprint(students_bp)
    app.register_blueprint(subjects_bp)
    app.register_blueprint(marks_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(teachers_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(reports_bp)

    @app.cli.command("init-db")
    def initialize_database():
        init_db(app.config["DATABASE"])
        click.echo("Student analytics database initialized successfully.")

    @app.cli.command("backup-db")
    @click.argument("destination", type=click.Path(dir_okay=False, path_type=str))
    def backup_database(destination):
        """Create an integrity-checked database backup at DESTINATION."""
        try:
            snapshot = create_database_backup(app.config["DATABASE"], destination)
        except (OSError, ValueError, sqlite3.Error) as error:
            raise click.ClickException(str(error)) from error
        click.echo(f"Database backup created at {snapshot}")

    @app.cli.command("create-admin")
    @click.option("--full-name", prompt="Full name", help="Administrator full name.")
    @click.option("--email", prompt="Email address", help="Administrator email address.")
    @click.option("--username", prompt="Username", help="Administrator login username.")
    @click.option(
        "--password",
        prompt=True,
        hide_input=True,
        confirmation_prompt=True,
        help="Administrator password (8-128 chars with upper, lower, digit, special).",
    )
    def create_admin(full_name, email, username, password):
        """Securely provision an Admin account from the command line."""
        full_name = full_name.strip()
        email = email.strip().lower()
        username = username.strip()

        if not _is_valid_full_name(full_name):
            raise click.ClickException(
                "Full name must be 2-100 characters containing only letters, "
                "spaces, periods, hyphens, or apostrophes."
            )
        if not email or len(email) > 150 or not EMAIL_PATTERN.fullmatch(email):
            raise click.ClickException("Please enter a valid email address.")
        if not USERNAME_PATTERN.fullmatch(username):
            raise click.ClickException(
                "Username must be 3-50 characters, start with a letter or "
                "number, and contain only letters, numbers, dots, underscores, or hyphens."
            )
        if (
            not password.strip()
            or not (8 <= len(password) <= 128)
            or not UPPERCASE_PATTERN.search(password)
            or not LOWERCASE_PATTERN.search(password)
            or not DIGIT_PATTERN.search(password)
            or not SPECIAL_CHAR_PATTERN.search(password)
        ):
            raise click.ClickException(
                "Password must be 8-128 characters and include at least one "
                "uppercase letter, one lowercase letter, one number, and one "
                "special character."
            )

        connection = get_connection(app.config["DATABASE"])
        try:
            existing_email = connection.execute(
                "SELECT id FROM users WHERE email = ? COLLATE NOCASE",
                (email,)
            ).fetchone()
            if existing_email:
                raise click.ClickException(
                    "An account with this email address already exists."
                )

            existing_username = connection.execute(
                "SELECT id FROM users WHERE username = ? COLLATE NOCASE",
                (username,)
            ).fetchone()
            if existing_username:
                raise click.ClickException("This username is already taken.")

            connection.execute("""
                INSERT INTO users
                (full_name, email, username, password_hash, role, student_id)
                VALUES (?, ?, ?, ?, ?, NULL)
            """, (
                full_name,
                email,
                username,
                generate_password_hash(password),
                ROLE_ADMIN,
            ))
            connection.commit()
            click.echo(
                f"Admin account '{username}' created successfully."
            )
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise click.ClickException(
                f"Unable to create Admin account: {exc}"
            )
        finally:
            connection.close()

    @app.errorhandler(400)
    def bad_request(error):
        return render_template(
            "error.html",
            status_code=400,
            title="Bad Request",
            message=error.description
            or "The request could not be processed. Please try again."
        ), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template(
            "error.html",
            status_code=403,
            title="Access Denied",
            message=error.description
            or "You do not have permission to access this page."
        ), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template(
            "error.html",
            status_code=404,
            title="Page Not Found",
            message="The requested page could not be found."
        ), 404

    @app.errorhandler(500)
    def internal_error(error):
        return render_template(
            "error.html",
            status_code=500,
            title="Internal Server Error",
            message="An unexpected error occurred. Please try again later."
        ), 500

    @app.route("/")
    def home():
        user = g.get("user")
        if user is not None:
            return redirect(get_dashboard_url(user["role"]))
        return render_template("index.html")

    @app.route("/health")
    def health():
        db_status = "ok"
        http_status = 200
        try:
            connection = get_connection(app.config["DATABASE"])
            try:
                connection.execute("SELECT 1").fetchone()
            finally:
                connection.close()
        except sqlite3.Error:
            db_status = "error"
            http_status = 503

        return jsonify({
            "application": "Student Performance Analytics System",
            "status": "Running" if http_status == 200 else "Degraded",
            "database": "SQLite",
            "database_status": db_status,
        }), http_status

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
