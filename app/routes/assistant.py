from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db, limiter
from app.models.conversations import Conversation, Message
from app.routes.documents import owned_document
from app.services.ai_service import AIUnavailable
from app.services.assistant_service import answer_question

assistant = Blueprint("assistant", __name__)


@assistant.route("/documents/<int:document_id>/assistant", methods=["GET", "POST"])
@login_required
@limiter.limit("12/minute", methods=["POST"])
def chat(document_id):
    document = owned_document(document_id)
    conversation = db.session.scalar(db.select(Conversation).filter_by(document_id=document.id))
    messages = conversation.messages if conversation else []
    if request.method == "GET":
        return render_template("assistant.html", document=document, messages=messages)
    question = request.form.get("question", "").strip()
    if not 1 <= len(question) <= 2000:
        return render_template("assistant.html", document=document, messages=messages,
                               error="Enter a question of up to 2,000 characters."), 400
    history = [{"role": item.role, "body": item.body} for item in messages[-12:]]
    try:
        answer = answer_question(document.content.text, history, question)
    except AIUnavailable as exc:
        return render_template("assistant.html", document=document, messages=messages, error=str(exc)), 503
    if conversation is None:
        conversation = Conversation(document_id=document.id)
        db.session.add(conversation)
    conversation.messages.extend([Message(role="student", body=question), Message(role="assistant", body=answer)])
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return "The conversation changed. Reload and try again.", 409
    return redirect(url_for("assistant.chat", document_id=document.id), code=303)


@assistant.post("/documents/<int:document_id>/assistant/clear")
@login_required
def clear(document_id):
    document = owned_document(document_id)
    conversation = db.session.scalar(db.select(Conversation).filter_by(document_id=document.id))
    if conversation:
        db.session.delete(conversation)
        db.session.commit()
    return redirect(url_for("assistant.chat", document_id=document.id), code=303)
