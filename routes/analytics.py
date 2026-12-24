from flask import Blueprint, render_template, current_app

from analytics.subject_analysis import get_subject_analysis

analytics_bp = Blueprint(
    "analytics",
    __name__,
    url_prefix="/analytics"
)


@analytics_bp.route("/subjects")
def subject_performance():
    subjects = get_subject_analysis(
        current_app.config["DATABASE"]
    )

    return render_template(
        "subject_analysis.html",
        subjects=subjects
    )
