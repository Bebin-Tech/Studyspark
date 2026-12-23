from sqlalchemy import func

from app.extensions import db


class Subject(db.Model):
    __tablename__ = "subjects"
    __table_args__ = (db.UniqueConstraint("user_id", "name"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Document(db.Model):
    __tablename__ = "documents"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=True, index=True)
    title = db.Column(db.String(160), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original = db.deferred(db.Column(db.LargeBinary, nullable=False))
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
    subject = db.relationship(Subject)
    conversation = db.relationship('Conversation', uselist=False, cascade='all, delete-orphan')
    quizzes = db.relationship('Quiz', cascade='all, delete-orphan', order_by='Quiz.id.desc()')
    summaries = db.relationship('Summary', cascade='all, delete-orphan', order_by='Summary.id.desc()')
    content = db.relationship("ExtractedContent", uselist=False, cascade="all, delete-orphan")


class ExtractedContent(db.Model):
    __tablename__ = "extracted_contents"
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
