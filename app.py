from flask import Flask, jsonify

from config import Config
from database import init_db


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    @app.cli.command("init-db")
    def initialize_database():
        init_db(app.config["DATABASE"])
        print("Student analytics database initialized successfully.")

    @app.route("/")
    def home():
        return jsonify({
            "application": "Student Performance Analytics System",
            "status": "Running",
            "database": "SQLite"
        })

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
