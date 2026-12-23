from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from app.models.activity import record_activity
from app.extensions import db, limiter
from app.models.documents import Document
from app.models.summaries import Summary
from app.routes.documents import owned_document, read_upload
from app.services.ai_service import AIUnavailable
from app.services.report_service import text_pdf
from app.services.summary_service import LANGUAGES, LENGTHS, summarize

summaries = Blueprint("summaries", __name__)


@summaries.route("/pdf-summarizer", methods=["GET", "POST"])
@login_required
@limiter.limit("6/minute", methods=["POST"])
def pdf_summarizer():
    if request.method == "GET":
        return render_template("pdf_summarizer.html")
    length, language = request.form.get("length"), request.form.get("language")
    if length not in LENGTHS or language not in LANGUAGES:
        return render_template("pdf_summarizer.html", error="Choose a valid length and language."), 400
    try:
        document = read_upload(request.files.get("file"), pdf_only=True)
    except ValueError as exc:
        return render_template("pdf_summarizer.html", error=str(exc)), 400

    db.session.add(document)
    record_activity(current_user.id, "document_uploaded")
    db.session.commit()
    try:
        body = summarize(document, length, language, pdf_upload=True)
    except AIUnavailable as exc:
        flash(f"Your PDF was saved. {exc} You can retry below.", "summary_error")
        return redirect(url_for("documents.detail", document_id=document.id, _anchor="study-summaries"), code=303)

    return save_summary(document, length, language, body)


@summaries.post("/documents/<int:document_id>/summaries")
@login_required
@limiter.limit("6/minute")
def create(document_id):
    document = owned_document(document_id)
    length, language = request.form.get("length"), request.form.get("language")
    if length not in LENGTHS or language not in LANGUAGES:
        return render_template("document.html", document=document, error="Choose a valid length and language."), 400
    try:
        body = summarize(document, length, language)
    except AIUnavailable as exc:
        return render_template("document.html", document=document, error=str(exc)), 503
    return save_summary(document, length, language, body)


def save_summary(document, length, language, body):
    summary = Summary(document_id=document.id, length=length, language=language, body=body)
    db.session.add(summary)
    record_activity(current_user.id, "summary_generated")
    db.session.commit()
    return redirect(url_for("summaries.detail", summary_id=summary.id), code=303)


def owned_summary(summary_id):
    return db.one_or_404(db.select(Summary).join(Document).where(
        Summary.id == summary_id, Document.user_id == current_user.id
    ))


@summaries.route("/summaries/<int:summary_id>", methods=["GET", "POST"])
@login_required
def detail(summary_id):
    summary = owned_summary(summary_id)
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if not 1 <= len(body) <= 30000:
            return render_template("summary.html", summary=summary, error="Enter up to 30,000 characters."), 400
        summary.body = body
        db.session.commit()
        return redirect(url_for("summaries.detail", summary_id=summary.id), code=303)
    return render_template("summary.html", summary=summary)


@summaries.get("/summaries/<int:summary_id>/pdf")
@login_required
def pdf(summary_id):
    summary = owned_summary(summary_id)
    response = send_file(text_pdf("Study notes", summary.body), mimetype="application/pdf",
                         as_attachment=True, download_name=f"summary-{summary.id}.pdf")
    response.headers["Cache-Control"] = "private, no-store"
    return response
