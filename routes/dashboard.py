from flask import Blueprint, current_app, render_template

from analytics.admin_analytics import get_admin_dashboard_data
from auth_utils import ROLE_ADMIN, login_required, roles_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/admin/dashboard")
@login_required
@roles_required(ROLE_ADMIN)
def admin_dashboard():
    dashboard_data = get_admin_dashboard_data(current_app.config["DATABASE"])
    return render_template("admin_dashboard.html", dashboard=dashboard_data)
