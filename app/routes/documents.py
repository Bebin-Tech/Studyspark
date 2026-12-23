from io import BytesIO
from pathlib import Path

from flask import Blueprint, abort, current_app, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from app.models.activity import record_activity
from app.extensions import db, limiter
from app.models.documents import Document, ExtractedContent, Subject
from app.services.document_service import extract_text

documents = Blueprint("documents", __name__, url_prefix="/documents")


def owned_document(document_id):
    return db.one_or_404(db.select(Document).filter_by(id=document_id, user_id=current_user.id))


def read_upload(upload, title="", *, pdf_only=False):
    if not upload or not upload.filename:
        raise ValueError("Choose a file to upload.")
    filename = secure_filename(upload.filename)
    title = title or Path(filename).stem
    if not filename or len(filename) > 255 or not 1 <= len(title) <= 160:
        raise ValueError("Check the filename, title, and subject lengths.")
    if pdf_only and Path(filename).suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF file to summarise.")
    limit = current_app.config["MAX_UPLOAD_BYTES"]
    original = upload.stream.read(limit + 1)
    if not original or len(original) > limit:
        raise ValueError(f"Choose a nonempty file no larger than {limit // (1024 * 1024)} MB.")
    return Document(user_id=current_user.id, title=title, filename=filename, original=original,
                    content=ExtractedContent(text=extract_text(filename, original)))


@documents.route("/", methods=["GET", "POST"])
@login_required
@limiter.limit("12/minute", methods=["POST"])
def library():
    query = request.args.get("q", "").strip()[:160]
    selection = db.select(Document).filter_by(user_id=current_user.id)
    if query:
        selection = selection.outerjoin(Subject).where(
            Document.title.icontains(query, autoescape=True) | Subject.name.icontains(query, autoescape=True)
        )
    files = db.session.scalars(selection.order_by(Document.created_at.desc(), Document.id.desc())).all()
    if request.method == "GET":
        return render_template("documents.html", files=files, query=query)
    subject_name = request.form.get("subject", "").strip()
    try:
        if len(subject_name) > 80:
            raise ValueError("Check the filename, title, and subject lengths.")
        document = read_upload(request.files.get("file"), request.form.get("title", "").strip())
    except ValueError as exc:
        return render_template("documents.html", files=files, query=query, error=str(exc)), 400

    subject = None
    if subject_name:
        subject = db.session.scalar(db.select(Subject).filter_by(user_id=current_user.id, name=subject_name))
        if subject is None:
            try:
                with db.session.begin_nested():
                    subject = Subject(user_id=current_user.id, name=subject_name)
                    db.session.add(subject)
            except IntegrityError:
                subject = db.session.scalar(db.select(Subject).filter_by(user_id=current_user.id, name=subject_name))
    document.subject = subject
    db.session.add(document)
    record_activity(current_user.id, "document_uploaded")
    db.session.commit()
    return redirect(url_for("documents.detail", document_id=document.id), code=303)


@documents.get("/<int:document_id>")
@login_required
def detail(document_id):
    return render_template("document.html", document=owned_document(document_id))


@documents.get("/<int:document_id>/download")
@login_required
def download(document_id):
    document = owned_document(document_id)
    response = send_file(BytesIO(document.original), as_attachment=True, download_name=document.filename,
                         mimetype="application/octet-stream", max_age=0)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@documents.post("/<int:document_id>/delete")
@login_required
def delete(document_id):
    db.session.delete(owned_document(document_id))
    db.session.commit()
    return redirect(url_for("documents.library"), code=303)
