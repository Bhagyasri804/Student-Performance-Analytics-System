import os
from datetime import timedelta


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

    # Session & cookie security settings.
    # Set SESSION_COOKIE_SECURE=true in HTTPS production deployments.
    SESSION_COOKIE_NAME = os.environ.get("SESSION_COOKIE_NAME", "spa_session")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get(
        "SESSION_COOKIE_SECURE", "false"
    ).lower() in ("true", "1", "yes")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
    SESSION_REFRESH_EACH_REQUEST = True
