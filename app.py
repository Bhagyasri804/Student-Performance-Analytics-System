from flask import Flask, jsonify

from config import Config
from database import init_db
from routes.students import students_bp
from routes.subjects import subjects_bp
from routes.marks import marks_bp
from routes.analytics import analytics_bp
from routes.auth import auth_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    init_db(app.config["DATABASE"])

    app.register_blueprint(students_bp)
    app.register_blueprint(subjects_bp)
    app.register_blueprint(marks_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(auth_bp)

    @app.cli.command("init-db")
    def initialize_database():
        init_db(app.config["DATABASE"])
        print("Student analytics database initialized successfully.")

    @app.route("/")
    def home():
        return jsonify({
            "application": "Student Performance Analytics System",
            "status": "Running",
            "database": "SQLite",
            "student_management": "/students/",
            "registration": "/auth/register"
        })

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
