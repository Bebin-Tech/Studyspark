from sqlalchemy import func

from app.extensions import db


class Quiz(db.Model):
    __tablename__ = "quizzes"
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    difficulty = db.Column(db.String(10), nullable=False)
    language = db.Column(db.String(2), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    questions = db.relationship("QuizQuestion", cascade="all, delete-orphan", order_by="QuizQuestion.id")
    attempts = db.relationship("QuizAttempt", cascade="all, delete-orphan")


class QuizQuestion(db.Model):
    __tablename__ = "quiz_questions"
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    answer = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, nullable=False)


class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    answers = db.relationship("QuizAnswer", cascade="all, delete-orphan", order_by="QuizAnswer.question_id")


class QuizAnswer(db.Model):
    __tablename__ = "quiz_answers"
    attempt_id = db.Column(db.Integer, db.ForeignKey("quiz_attempts.id", ondelete="CASCADE"), primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("quiz_questions.id", ondelete="CASCADE"), primary_key=True)
    response = db.Column(db.Text, nullable=False)
    correct = db.Column(db.Boolean, nullable=False)
    question = db.relationship(QuizQuestion)
