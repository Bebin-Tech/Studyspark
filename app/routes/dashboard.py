from flask import Blueprint, render_template
from flask_login import current_user, login_required

from app.services.analytics_service import snapshot

dashboard = Blueprint("dashboard", __name__)


@dashboard.get("/dashboard")
@login_required
def home():
    return render_template("dashboard.html", stats=snapshot(current_user.id))
