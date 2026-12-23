from sqlalchemy import func

from app.extensions import db


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event = db.Column(db.String(32), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), index=True)

def record_activity(user_id, event):
    db.session.add(ActivityLog(user_id=user_id, event=event))
