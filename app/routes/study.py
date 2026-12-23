from datetime import date, timedelta

from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db, limiter
from app.models.activity import record_activity
from app.models.documents import Document
from app.models.planner import Task
from app.models.study import RevisionPlan, StudyAid
from app.routes.documents import owned_document
from app.services.ai_service import AIUnavailable
from app.services.study_service import TOOLS, make_aid
from app.services.summary_service import LANGUAGES

study = Blueprint("study", __name__)
REVISION_OFFSETS = (1, 3, 7)


def workspace(document, error=None, status=200):
    alternatives = db.session.scalars(db.select(Document).filter_by(user_id=current_user.id).where(
        Document.id != document.id
    ).order_by(Document.title, Document.id)).all()
    aids = db.session.scalars(db.select(StudyAid).filter_by(document_id=document.id).order_by(
        StudyAid.id.desc()
    ).limit(20)).all()
    return render_template("study.html", document=document, alternatives=alternatives, aids=aids, tools=TOOLS,
                           revision=db.session.get(RevisionPlan, document.id), offsets=REVISION_OFFSETS,
                           today=date.today(), error=error), status


@study.route("/documents/<int:document_id>/study", methods=["GET", "POST"])
@login_required
@limiter.limit("8/minute", methods=["POST"])
def tools(document_id):
    document = owned_document(document_id)
    if request.method == "GET":
        return workspace(document)
    kind = request.form.get("kind")
    language = request.form.get("language")
    if kind not in TOOLS or language not in LANGUAGES:
        return workspace(document, "Choose a study tool and language.", 400)

    inputs = {"notes": {"title": document.title, "text": document.content.text}}
    if kind == "compare":
        other_id = request.form.get("other_id", type=int)
        if other_id is None or other_id == document.id:
            return workspace(document, "Choose a different document to compare.", 400)
        other = owned_document(other_id)
        inputs["comparison_notes"] = {"title": other.title, "text": other.content.text}
    if kind in {"evaluate", "examples"}:
        prompt = request.form.get("prompt", "").strip()
        if not 1 <= len(prompt) <= 1000:
            return workspace(document, "Enter a question or concept of up to 1,000 characters.", 400)
        inputs["question" if kind == "evaluate" else "concept"] = prompt
    if kind == "evaluate":
        answer = request.form.get("answer", "").strip()
        if not 1 <= len(answer) <= 5000:
            return workspace(document, "Enter an answer of up to 5,000 characters.", 400)
        inputs["student_answer"] = answer
    if kind == "plan":
        today = date.today()
        try:
            exam = date.fromisoformat(request.form.get("exam_date", ""))
        except ValueError:
            return workspace(document, "Choose an exam date.", 400)
        if not today < exam <= today + timedelta(days=365):
            return workspace(document, "Choose an exam date within the next year.", 400)
        inputs.update(study_date=today.isoformat(), exam_date=exam.isoformat())
    try:
        result = make_aid(kind, language, inputs)
    except AIUnavailable as exc:
        return workspace(document, str(exc), 503)
    if "question" in inputs:
        result.update(question=inputs["question"], answer=inputs["student_answer"])
    if "concept" in inputs:
        result["concept"] = inputs["concept"]
    if "comparison_notes" in inputs:
        result["comparison"] = inputs["comparison_notes"]["title"]
    if "exam_date" in inputs:
        result["exam_date"] = inputs["exam_date"]
    aid = StudyAid(document_id=document.id, kind=kind, language=language, content=result)
    db.session.add(aid)
    record_activity(current_user.id, "study_aid_generated")
    db.session.commit()
    return redirect(url_for("study.result", document_id=document.id, aid_id=aid.id), code=303)


@study.get("/documents/<int:document_id>/study/<int:aid_id>")
@login_required
def result(document_id, aid_id):
    document = owned_document(document_id)
    aid = db.one_or_404(db.select(StudyAid).filter_by(id=aid_id, document_id=document.id))
    return render_template("study_result.html", document=document, aid=aid, title=TOOLS[aid.kind][0])


@study.post("/documents/<int:document_id>/revision")
@login_required
def schedule(document_id):
    document = owned_document(document_id)
    if db.session.get(RevisionPlan, document.id) is None:
        try:
            start = date.fromisoformat(request.form.get("start_date", ""))
        except ValueError:
            return workspace(document, "Choose a valid study date.", 400)
        today = date.today()
        if not today <= start <= today + timedelta(days=365):
            return workspace(document, "Choose a study date within the next year.", 400)
        db.session.add(RevisionPlan(document_id=document.id, start_date=start))
        db.session.add_all(
            Task(user_id=current_user.id, title=f"Review day {offset}: {document.title}"[:160],
                 due_date=start + timedelta(days=offset), priority="Medium", status="Pending")
            for offset in REVISION_OFFSETS
        )
        record_activity(current_user.id, "revision_scheduled")
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            if db.session.get(RevisionPlan, document.id) is None:
                raise
    return redirect(url_for("planner.index"), code=303)
