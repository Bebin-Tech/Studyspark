from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.models.activity import record_activity
from app.extensions import db, limiter
from app.models.documents import Document
from app.models.quizzes import Quiz, QuizAnswer, QuizAttempt, QuizQuestion
from app.routes.documents import owned_document
from app.services.ai_service import AIUnavailable
from app.services.quiz_service import KINDS, make_questions, normalize
from app.services.summary_service import LANGUAGES

quizzes = Blueprint("quizzes", __name__)


@quizzes.post("/documents/<int:document_id>/quizzes")
@login_required
@limiter.limit("6/minute")
def create(document_id):
    document = owned_document(document_id)
    count = request.form.get("count", type=int)
    kind = request.form.get("kind")
    language = request.form.get("language")
    difficulty = request.form.get("difficulty")
    if count not in range(1, 16) or kind not in KINDS or language not in LANGUAGES or difficulty not in {"easy", "medium", "hard"}:
        return render_template("document.html", document=document, quiz_error="Choose valid quiz settings."), 400
    try:
        questions = make_questions(document.content.text, count, kind, difficulty, language)
    except AIUnavailable as exc:
        return render_template("document.html", document=document, quiz_error=str(exc)), 503
    quiz = Quiz(document_id=document.id, difficulty=difficulty, language=language,
                questions=[QuizQuestion(**question) for question in questions])
    db.session.add(quiz)
    db.session.commit()
    return redirect(url_for("quizzes.take", quiz_id=quiz.id), code=303)


@quizzes.route("/quizzes/<int:quiz_id>", methods=["GET", "POST"])
@login_required
def take(quiz_id):
    quiz = db.one_or_404(db.select(Quiz).join(Document).where(Quiz.id == quiz_id, Document.user_id == current_user.id))
    if request.method == "GET":
        return render_template("quiz.html", quiz=quiz)
    answers = []
    for question in quiz.questions:
        value = request.form.get(f"q{question.id}", "").strip()
        if len(value) > 2000 or (value and question.options and value not in question.options):
            abort(400)
        answers.append(QuizAnswer(question=question, response=value, correct=bool(value) and (
            normalize(value) == normalize(question.answer)
        )))
    attempt = QuizAttempt(quiz_id=quiz.id, score=sum(answer.correct for answer in answers),
                          total=len(answers), answers=answers)
    db.session.add(attempt)
    record_activity(current_user.id, "quiz_submitted")
    db.session.commit()
    return redirect(url_for("quizzes.result", attempt_id=attempt.id), code=303)


@quizzes.get("/quiz-results/<int:attempt_id>")
@login_required
def result(attempt_id):
    attempt = db.one_or_404(db.select(QuizAttempt).join(Quiz).join(Document).where(
        QuizAttempt.id == attempt_id, Document.user_id == current_user.id
    ))
    return render_template("quiz_result.html", attempt=attempt, percentage=round(100 * attempt.score / attempt.total))
