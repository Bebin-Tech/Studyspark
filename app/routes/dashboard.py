from flask import Blueprint, render_template
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.models.documents import Document

dashboard = Blueprint("dashboard", __name__)


@dashboard.get("/dashboard")
@login_required
def home():
    owned = Document.user_id == current_user.id
    total = db.session.scalar(db.select(func.count(Document.id)).where(owned))
    recent = db.session.scalars(db.select(Document).where(owned).order_by(
        Document.created_at.desc(), Document.id.desc()
    ).limit(5)).all()
    return render_template("dashboard.html", document_total=total, recent_documents=recent)
