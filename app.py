from flask import Flask, g, jsonify, render_template

from auth_utils import (
    generate_csrf_token, get_dashboard_url,
    load_current_user, protect_csrf
)
from config import Config
from database import init_db
from routes.students import students_bp
from routes.subjects import subjects_bp
from routes.marks import marks_bp
from routes.analytics import analytics_bp
from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.teachers import teachers_bp
from routes.attendance import attendance_bp
from routes.users import users_bp
from routes.reports import reports_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    init_db(app.config["DATABASE"])

    app.before_request(load_current_user)
    app.before_request(protect_csrf)

    @app.context_processor
    def inject_auth_context():
        user = g.get("user")
        return {
            "csrf_token": generate_csrf_token,
            "current_user": user,
            "home_url": get_dashboard_url(user["role"]) if user else None,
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
        print("Student analytics database initialized successfully.")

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

    @app.route("/")
    def home():
        return jsonify({
            "application": "Student Performance Analytics System",
            "status": "Running",
            "database": "SQLite",
            "login": "/auth/login",
            "registration": "/auth/register",
            "admin_dashboard": "/admin/dashboard",
            "teacher_dashboard": "/teacher/dashboard",
            "student_dashboard": "/student/dashboard",
            "student_management": "/students/",
        })

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
