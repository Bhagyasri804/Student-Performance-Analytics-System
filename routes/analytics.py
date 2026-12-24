from flask import Blueprint, render_template, current_app

from analytics.subject_analysis import get_subject_analysis
from auth_utils import ROLE_ADMIN, ROLE_STUDENT, ROLE_TEACHER, roles_required

analytics_bp = Blueprint(
    "analytics",
    __name__,
    url_prefix="/analytics"
)


@analytics_bp.route("/subjects")
@roles_required(ROLE_ADMIN, ROLE_TEACHER, ROLE_STUDENT)
def subject_performance():
    subjects = get_subject_analysis(
        current_app.config["DATABASE"]
    )

    return render_template(
        "subject_analysis.html",
        subjects=subjects
    )
