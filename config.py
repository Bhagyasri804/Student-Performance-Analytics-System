import os


class Config:
    SECRET_KEY = os.environ.get(
        "SECRET_KEY",
        "student-analytics-development-key"
    )

    DATABASE = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "instance",
        "student_analytics.db"
    )
