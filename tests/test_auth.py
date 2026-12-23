import re

import pytest
from flask_migrate import upgrade
from sqlalchemy import inspect

from app import create_app
from app.extensions import db
from app.models import User
from app.routes.auth import issue_reset_token

PASSWORD = "a long test password"


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.sqlite3'}",
        "RATELIMIT_ENABLED": False,
    })
    with app.app_context():
        upgrade()
        assert {"alembic_version", "users", "user_profiles"} <= set(inspect(db.engine).get_table_names())
    return app


def submit(client, path, **data):
    page = client.get("/profile" if path == "/logout" else path)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True))[1]
    return client.post(path, data={**data, "csrf_token": token})


def register(client):
    return submit(client, "/register", full_name="Student", email="student@example.com",
                  password=PASSWORD, confirm_password=PASSWORD)


def test_account_lifecycle(app):
    client = app.test_client()
    assert client.get("/profile").status_code == 302
    assert client.post("/register").status_code == 400
    assert register(client).status_code == 303
    assert register(client).status_code == 409
    assert submit(client, "/login", email="student@example.com", password="wrong").status_code == 401
    assert submit(client, "/login", email="STUDENT@example.com", password=PASSWORD).status_code == 303
    assert submit(client, "/profile", full_name="Updated Student").status_code == 303
    assert b"Updated Student" in client.get("/profile").data
    assert submit(client, "/logout").status_code == 303
    assert client.get("/profile").status_code == 302
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user.password_hash != PASSWORD
        assert user.profile.full_name == "Updated Student"


def test_reset_is_single_use_and_revokes_sessions(app):
    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    with app.app_context():
        token = issue_reset_token(db.session.scalar(db.select(User)))
    path = f"/reset/{token}"
    reset_client = app.test_client()
    new_password = "a different password"
    assert submit(reset_client, path, password=new_password, confirm_password=new_password).status_code == 303
    assert reset_client.get(path).status_code == 400
    assert client.get("/profile").status_code == 302
    assert submit(client, "/login", email="student@example.com", password=new_password).status_code == 303

def test_dashboard_uses_signed_in_profile(app):
    client = app.test_client()
    assert client.get("/dashboard").status_code == 302
    assert register(client).status_code == 303
    response = submit(client, "/login", email="student@example.com", password=PASSWORD)
    assert response.location == "/dashboard"
    response = client.get(response.location)
    assert b"Welcome, Student." in response.data
    assert b"student@example.com" in response.data

def test_document_upload_search_download_and_isolation(app):
    from io import BytesIO

    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    assert submit(client, "/documents/", file=(BytesIO(b"bad"), "notes.exe")).status_code == 400
    uploaded = submit(client, "/documents/", title="Cell biology", subject="Science",
                      file=(BytesIO(b"Cells make up living organisms."), "notes.txt"))
    assert uploaded.status_code == 303
    path = uploaded.location
    assert b"Cells make up living organisms." in client.get(path).data
    assert b"Cell biology" in client.get("/documents/?q=Science").data
    assert b"1 uploaded" in client.get("/dashboard").data
    assert client.get(path + "/download").data == b"Cells make up living organisms."

    other = app.test_client()
    assert submit(other, "/register", full_name="Other", email="other@example.com",
                  password=PASSWORD, confirm_password=PASSWORD).status_code == 303
    assert submit(other, "/login", email="other@example.com", password=PASSWORD).status_code == 303
    assert other.get(path).status_code == 404
    assert other.get(path + "/download").status_code == 404
    assert b"Cell biology" not in other.get("/documents/").data
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get(path).get_data(as_text=True))[1]
    assert client.post(path + "/delete", data={"csrf_token": token}).status_code == 303
    assert client.get(path).status_code == 404

def test_summary_generation_history_edit_and_pdf(app, monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    client_factory = MagicMock()
    create = client_factory.return_value.__enter__.return_value.responses.create
    create.return_value = SimpleNamespace(status="completed", output_text="Introduction\nCells are the units of life.")
    monkeypatch.setattr("app.services.ai_service.OpenAI", client_factory)
    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    document = submit(client, "/documents/", file=(BytesIO(b"Cells are the units of life."), "biology.txt")).location
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get(document).get_data(as_text=True))[1]
    options = {"csrf_token": token, "length": "short", "language": "ta"}
    first = client.post(document + "/summaries", data=options)
    assert first.status_code == 303
    assert "Tamil" in create.call_args.kwargs["instructions"]
    assert "Cells are the units of life." in create.call_args.kwargs["input"]
    assert create.call_args.kwargs["store"] is False
    second = client.post(document + "/summaries", data=options)
    assert second.status_code == 303
    assert first.location != second.location
    assert first.location.encode() in client.get(document).data
    assert submit(client, first.location, body="Edited summary.").status_code == 303
    assert b"Edited summary." in client.get(first.location).data
    assert client.get(first.location + "/pdf").data.startswith(b"%PDF-")
    monkeypatch.delenv("OPENAI_API_KEY")
    assert client.post(document + "/summaries", data=options).status_code == 503

def test_pdf_summarizer_uploads_generates_and_keeps_pdf_on_provider_failure(app, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock
    from urllib.parse import urlsplit

    import pymupdf

    from app.models.documents import Document
    from app.models.summaries import Summary
    from app.services.ai_service import AIUnavailable

    path = "/pdf-summarizer"
    client = app.test_client()
    assert client.get(path).status_code == 302
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    assert b"PDF Summarizer" in client.get(path).data
    assert submit(client, path, length="short", language="en", file=(BytesIO(b"notes"), "notes.txt")).status_code == 400
    assert submit(client, path, length="invalid", language="en").status_code == 400

    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Cells are the units of life.")
        original = pdf.tobytes()
    generate = Mock(side_effect=["Cells form the basis of life.", AIUnavailable("Try again shortly.")])
    monkeypatch.setattr("app.services.summary_service.generate", generate)

    result = submit(client, path, length="short", language="ta", file=(BytesIO(original), "notes.PDF"))
    assert result.status_code == 303 and result.location.startswith("/summaries/")
    assert "Tamil" in generate.call_args.args[0] and "about 200 words" in generate.call_args.args[0]
    assert "Cells are the units of life." in generate.call_args.args[1]
    assert b"Cells form the basis of life." in client.get(result.location).data
    assert client.get(result.location + "/pdf").data.startswith(b"%PDF-")

    fallback = submit(client, path, length="medium", language="en", file=(BytesIO(original), "retry.pdf"))
    target = urlsplit(fallback.location)
    assert fallback.status_code == 303 and target.fragment == "study-summaries"
    assert b"Your PDF was saved." in client.get(target.path).data
    assert client.get(target.path + "/download").data == original
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Document.id))) == 2
        assert db.session.scalar(db.select(db.func.count(Summary.id))) == 1


def test_free_pdf_summarizer_retries_an_incomplete_response(app, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.services.ai_service import AIUnavailable
    from app.services.summary_service import summarize

    app.config["AI_PROVIDER"] = "openrouter-free"
    notes = SimpleNamespace(title="Library", content=SimpleNamespace(text="The library has seven rooms."))
    provider = Mock(side_effect=[AIUnavailable("Incomplete response"), "The library has seven rooms."])
    monkeypatch.setattr("app.services.summary_service.generate", provider)
    with app.app_context():
        assert summarize(notes, "short", "en", pdf_upload=True) == "The library has seven rooms."
    assert provider.call_count == 2
    assert provider.call_args.kwargs == {"max_output_tokens": 4500, "deadline": 35, "reasoning_effort": "low"}
    assert "omit unsupported sections" in provider.call_args.args[0]


def test_quiz_keeps_answers_private_and_stores_score(app, monkeypatch):
    from io import BytesIO
    from app.models.quizzes import QuizAttempt

    monkeypatch.setattr("app.routes.quizzes.make_questions", lambda *args: [
        {"prompt": "Name the basic unit of life.", "options": [], "answer": "Cell",
         "explanation": "Cells are the basic units of living organisms."}
    ])
    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    document = submit(client, "/documents/", file=(BytesIO(b"Cells are the units of life."), "biology.txt")).location
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get(document).get_data(as_text=True))[1]
    response = client.post(document + "/quizzes", data={
        "csrf_token": token, "count": "1", "kind": "short", "difficulty": "easy", "language": "en",
    })
    assert response.status_code == 303
    quiz = client.get(response.location)
    assert b"Cell" not in quiz.data
    assert b"living organisms" not in quiz.data
    name = re.search(r'name="(q[0-9]+)"', quiz.get_data(as_text=True))[1]
    result = submit(client, response.location, **{name: "cell."})
    assert result.status_code == 303
    content = client.get(result.location).data
    assert b"100%" in content and b"living organisms" in content
    with app.app_context():
        attempt = db.session.scalar(db.select(QuizAttempt))
        assert (attempt.score, attempt.total) == (1, 1)

def test_assistant_persists_context_and_clears(app, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    answer = Mock(return_value="The notes describe cells.")
    monkeypatch.setattr("app.routes.assistant.answer_question", answer)
    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    document = submit(client, "/documents/", file=(BytesIO(b"Cells are the units of life."), "biology.txt")).location
    path = document + "/assistant"
    assert submit(client, path, question="What do these notes cover?").status_code == 303
    assert b"The notes describe cells." in client.get(path).data
    assert submit(client, path, question="Explain that.").status_code == 303
    assert len(answer.call_args.args[1]) == 2
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get(path).get_data(as_text=True))[1]
    assert client.post(path + "/clear", data={"csrf_token": token}).status_code == 303
    assert b"The notes describe cells." not in client.get(path).data

def test_planner_create_edit_calendar_and_delete(app):
    import datetime

    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    day = datetime.date.today().isoformat()
    task = {"title": "Review cells", "due_date": day, "priority": "High", "status": "Pending"}
    assert submit(client, "/planner", **task).status_code == 303
    assert b"Review cells" in client.get(f"/planner?view=week&date={day}").data
    assert b"<table" in client.get(f"/planner?view=calendar&date={day}").data
    task["status"] = "Completed"
    assert submit(client, "/planner/1", **task).status_code == 303
    assert b"1 completed" in client.get("/planner").data
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/planner/1").get_data(as_text=True))[1]
    assert client.post("/planner/1/delete", data={"csrf_token": token}).status_code == 303
    assert client.get("/planner/1").status_code == 404

def test_analytics_and_report_use_saved_records(app):
    from datetime import date
    from app.models.planner import Task
    from app.models.documents import Document, ExtractedContent, Subject
    from app.models.quizzes import Quiz, QuizAttempt
    import pymupdf

    client = app.test_client()
    assert client.get("/analytics/report").status_code == 302
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    with app.app_context():
        user_id = db.session.scalar(db.select(User.id))
        document = Document(user_id=user_id, filename="biology.txt", title="Cells", original=b"notes",
                            content=ExtractedContent(text="notes"), subject=Subject(user_id=user_id, name="Biology"))
        document.quizzes.append(Quiz(difficulty="medium", language="en", attempts=[QuizAttempt(score=3, total=4)]))
        db.session.add_all([document, Task(user_id=user_id, title="Study cells", due_date=date.today(),
                                          priority="High", status="Completed")])
        db.session.commit()
    analytics = client.get("/analytics").data
    assert b"75.0%" in analytics and b"Biology" in analytics
    dashboard = client.get("/dashboard").data
    assert b"75.0%" in dashboard and b"Cells" in dashboard
    assert b"10 points" in dashboard and b"1-day quiz streak" in dashboard
    report = client.get("/analytics/report")
    assert report.mimetype == "application/pdf"
    with pymupdf.open(stream=report.data, filetype="pdf") as pdf:
        body = "".join(page.get_text() for page in pdf)
    assert "Student" in body and "Biology: 75.0%" in body and "Completed: 1" in body

def test_pdf_docx_and_corrupt_extraction():
    from io import BytesIO
    import pymupdf
    from docx import Document
    from app.services.document_service import extract_text

    doc = Document()
    doc.add_paragraph("DOCX study notes")
    buffer = BytesIO()
    doc.save(buffer)
    assert extract_text("notes.docx", buffer.getvalue()) == "DOCX study notes"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((50, 50), "PDF study notes")
        assert extract_text("notes.pdf", pdf.tobytes()) == "PDF study notes"
    for filename in ("broken.pdf", "broken.docx", "broken.txt"):
        with pytest.raises(ValueError):
            extract_text(filename, b"\xff\x00")


def test_activity_log_and_security_headers(app):
    from io import BytesIO
    from app.models.activity import ActivityLog

    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    assert submit(client, "/documents/", file=(BytesIO(b"private notes"), "notes.txt")).status_code == 303
    dashboard = client.get("/dashboard")
    assert b"Document uploaded" in dashboard.data
    assert dashboard.headers["Cache-Control"] == "private, no-store"
    assert dashboard.headers["X-Content-Type-Options"] == "nosniff"
    assert dashboard.headers["Referrer-Policy"] == "same-origin"
    assert "frame-ancestors 'none'" in dashboard.headers["Content-Security-Policy"]
    with app.app_context():
        event = db.session.scalar(db.select(ActivityLog))
        assert event.event == "document_uploaded"
        assert db.session.connection().exec_driver_sql("PRAGMA foreign_keys").scalar() == 1

@pytest.fixture
def smtp_inbox(app):
    from email import policy
    from email.parser import BytesParser
    from queue import Queue
    from socketserver import StreamRequestHandler, TCPServer
    from threading import Thread

    messages = Queue()

    class SMTPHandler(StreamRequestHandler):
        def handle(self):
            self.wfile.write(b"220 local SMTP test server\r\n")
            for line in self.rfile:
                command = line.split(maxsplit=1)[0].upper()
                if command == b"QUIT":
                    self.wfile.write(b"221 Bye\r\n")
                    return
                if command == b"DATA":
                    self.wfile.write(b"354 End with a dot\r\n")
                    data = bytearray()
                    for chunk in self.rfile:
                        if chunk == b".\r\n":
                            break
                        data.extend(chunk)
                    messages.put(BytesParser(policy=policy.default).parsebytes(bytes(data)))
                self.wfile.write(b"250 OK\r\n")

    with TCPServer(("127.0.0.1", 0), SMTPHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        app.config.update(RESET_BASE_URL="https://study.example.test", SMTP_HOST="127.0.0.1",
                          SMTP_PORT=server.server_address[1], SMTP_SECURITY="plain",
                          SMTP_FROM="study@example.test", SMTP_USERNAME="", SMTP_PASSWORD="")
        try:
            yield messages
        finally:
            server.shutdown()
            thread.join()


def test_password_reset_email_round_trip(app, smtp_inbox):
    from urllib.parse import urlsplit

    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    reset_client = app.test_client()
    assert b"Forgot password?" in reset_client.get("/login").data
    assert reset_client.post("/forgot-password", data={"email": "student@example.com"}).status_code == 400
    known = submit(reset_client, "/forgot-password", email="STUDENT@example.com")
    unknown = submit(reset_client, "/forgot-password", email="unknown@example.com")
    assert known.status_code == unknown.status_code == 200
    confirmation = b"If an account uses that email address, a reset link will be sent."
    assert confirmation in known.data and confirmation in unknown.data

    email = smtp_inbox.get(timeout=10)
    assert email["To"] == "student@example.com"
    assert email["Subject"] == "Reset your StudySpark password"
    link = urlsplit(re.search(r"https://\S+", email.get_content())[0])
    assert (link.netloc, link.path) == ("study.example.test", "/reset")
    assert link.fragment and not link.query
    assert b"password_reset.js" in reset_client.get(link.path).data

    password = "a new email reset password"
    mismatch = submit(reset_client, link.path, reset_token=link.fragment, password=password, confirm_password="wrong")
    assert mismatch.status_code == 400
    assert link.fragment.encode() in mismatch.data
    reset = submit(reset_client, link.path, reset_token=link.fragment, password=password, confirm_password=password)
    assert reset.status_code == 303
    assert submit(reset_client, link.path, reset_token=link.fragment, password=password, confirm_password=password).status_code == 400
    assert client.get("/profile").status_code == 302
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 401
    assert submit(client, "/login", email="student@example.com", password=password).status_code == 303
    notice = smtp_inbox.get(timeout=10)
    assert notice["Subject"] == "Your StudySpark password was reset"
    assert password not in notice.get_content()
    assert smtp_inbox.empty()


def test_password_reset_rejects_unconfigured_mail(app):
    app.config["SMTP_HOST"] = ""
    client = app.test_client()
    assert submit(client, "/forgot-password", email="student@example.com").status_code == 503

def test_study_tools_save_outputs_and_enforce_document_ownership(app, monkeypatch):
    import json
    from datetime import date, timedelta
    from io import BytesIO
    from unittest.mock import Mock

    from app.models.study import StudyAid

    ai = Mock(side_effect=[
        '[{"front": "What stores the genome?", "back": "The nucleus."}]',
        "Flag the incomplete definition.",
        "Both notes describe cells.",
        "The answer correctly identifies the nucleus.",
        "A library archive is an illustrative analogy.",
        "Review cells before the exam.",
        "invalid JSON",
    ])
    monkeypatch.setattr("app.services.study_service.generate", ai)
    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    first = submit(client, "/documents/", file=(BytesIO(b"The nucleus stores the genome."), "cells.txt")).location
    second = submit(client, "/documents/", file=(BytesIO(b"Cells contain organelles."), "organelles.txt")).location
    path = first + "/study"
    assert b"Study tools" in client.get(first).data
    assert b"Listen to notes" in client.get(first).data
    exam = (date.today() + timedelta(days=7)).isoformat()
    cases = [
        ("flashcards", {}, b"The nucleus."),
        ("gaps", {}, b"Flag the incomplete definition."),
        ("compare", {"other_id": second.rsplit("/", 1)[1]}, b"Both notes describe cells."),
        ("evaluate", {"prompt": "Where is the genome stored?", "answer": "Nucleus"},
         b"The answer correctly identifies the nucleus."),
        ("examples", {"prompt": "Nucleus"}, b"A library archive is an illustrative analogy."),
        ("plan", {"exam_date": exam}, b"Review cells before the exam."),
    ]
    results = []
    for kind, fields, expected in cases:
        response = submit(client, path, kind=kind, language="en", **fields)
        assert response.status_code == 303
        results.append(response.location)
        assert expected in client.get(response.location).data
    assert b"<details>" in client.get(results[0]).data
    assert json.loads(ai.call_args_list[2].args[1])["comparison_notes"]["text"] == "Cells contain organelles."
    assert json.loads(ai.call_args_list[3].args[1])["student_answer"] == "Nucleus"
    assert json.loads(ai.call_args_list[5].args[1])["exam_date"] == exam
    assert submit(client, path, kind="flashcards", language="en").status_code == 503
    assert submit(client, path, kind="evaluate", language="en", prompt="A question").status_code == 400
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(StudyAid.id))) == 6
    other = app.test_client()
    assert submit(other, "/register", full_name="Other", email="other@example.com",
                  password=PASSWORD, confirm_password=PASSWORD).status_code == 303
    assert submit(other, "/login", email="other@example.com", password=PASSWORD).status_code == 303
    assert other.get(results[0]).status_code == 404
    other_doc = submit(other, "/documents/", file=(BytesIO(b"Other notes."), "other.txt")).location
    assert submit(other, other_doc + "/study", kind="compare", language="en",
                  other_id=first.rsplit("/", 1)[1]).status_code == 404
    assert ai.call_count == 7


def test_free_exam_plan_saves_a_schedule_when_ai_is_unavailable(app, monkeypatch):
    from datetime import date, timedelta
    from io import BytesIO
    from unittest.mock import Mock

    from app.services.ai_service import AIUnavailable

    app.config["AI_PROVIDER"] = "openrouter-free"
    provider = Mock(side_effect=AIUnavailable("Provider timeout"))
    monkeypatch.setattr("app.services.study_service.generate", provider)
    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    notes = b"The nucleus stores the genome."
    document = submit(client, "/documents/", file=(BytesIO(notes), "cells.txt")).location
    today = date.today()
    exam = today + timedelta(days=7)
    result = submit(client, document + "/study", kind="plan", language="en", exam_date=exam.isoformat())
    assert result.status_code == 303
    page = client.get(result.location).data
    assert b"The AI provider was unavailable" in page
    assert notes in page
    assert all(day.isoformat().encode() in page for day in (today, today + timedelta(days=3), exam))
    assert provider.call_args.kwargs == {"max_output_tokens": 1200, "deadline": 15}


def test_free_flashcards_retry_incomplete_generation(app, monkeypatch):
    from unittest.mock import Mock

    from app.services.ai_service import AIUnavailable
    from app.services.study_service import make_aid

    app.config["AI_PROVIDER"] = "openrouter-free"
    provider = Mock(side_effect=[
        AIUnavailable("AI did not return a complete response"),
        '[{"front": "What powers the cell?", "back": "ATP."}]',
    ])
    monkeypatch.setattr("app.services.study_service.generate", provider)
    with app.app_context():
        result = make_aid("flashcards", "en", {"notes": {"title": "Cells", "text": "ATP powers the cell."}})
    assert result == {"cards": [{"front": "What powers the cell?", "back": "ATP."}]}
    assert provider.call_count == 2
    assert all(call.kwargs["deadline"] == 25 for call in provider.call_args_list)


def test_revision_schedule_adds_planner_tasks_once(app):
    from datetime import date, timedelta
    from io import BytesIO
    from app.models.planner import Task

    client = app.test_client()
    assert register(client).status_code == 303
    assert submit(client, "/login", email="student@example.com", password=PASSWORD).status_code == 303
    document = submit(client, "/documents/", file=(BytesIO(b"Revision notes."), "revision.txt")).location
    today = date.today()
    for _ in range(2):
        html = client.get(document + "/study").get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', html)[1]
        response = client.post(document + "/revision", data={"csrf_token": token, "start_date": today.isoformat()})
        assert response.status_code == 303
        assert b"Review day 1" in client.get(response.location).data
    with app.app_context():
        dates = db.session.scalars(db.select(Task.due_date).order_by(Task.due_date)).all()
        assert dates == [today + timedelta(days=offset) for offset in (1, 3, 7)]


def test_reward_streak_and_points_use_distinct_quizzes():
    from datetime import date, timedelta
    from app.services.analytics_service import rewards

    today = date.today()
    days = {today - timedelta(days=offset) for offset in (1, 2, 3, 5)}
    assert rewards({1, 2}, days, today) == {
        "points": 20, "streak": 3, "badges": ["First quiz", "Three-day streak"],
    }

def test_hosted_reset_publishes_to_queue(app, monkeypatch):
    from unittest.mock import Mock
    from app.services.mail_service import PASSWORD_MAIL_TOPIC

    publisher = Mock()
    monkeypatch.setattr("vercel.queue.sync.QueueClient", publisher)
    app.config.update(VERCEL_HOSTED=True, RESET_BASE_URL="https://study.example.test",
                      SMTP_HOST="smtp.example.test", SMTP_PORT=587, SMTP_SECURITY="starttls",
                      SMTP_FROM="study@example.test", SMTP_USERNAME="", SMTP_PASSWORD="")
    client = app.test_client()
    assert submit(client, "/forgot-password", email="unknown@example.com").status_code == 200
    publisher.return_value.send.assert_called_once_with(
        PASSWORD_MAIL_TOPIC, {"kind": "reset", "email": "unknown@example.com", "reset_path": "/reset"},
        retention=600,
    )


def test_hosted_password_worker_sends_mail_in_app_context(app, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from app.services import vercel_mail_worker

    app.config.update(VERCEL_HOSTED=True, RESET_BASE_URL="https://study.example.test",
                      SMTP_HOST="smtp.example.test", SMTP_PORT=587, SMTP_SECURITY="starttls",
                      SMTP_FROM="study@example.test", SMTP_USERNAME="", SMTP_PASSWORD="")
    assert register(app.test_client()).status_code == 303
    monkeypatch.setattr(vercel_mail_worker, "worker_app", lambda: app)
    mail = Mock()
    monkeypatch.setattr("app.routes.auth.send_mail", mail)
    vercel_mail_worker.send_password_mail(SimpleNamespace(payload={
        "kind": "reset", "email": "student@example.com", "reset_path": "/reset",
    }))
    vercel_mail_worker.send_password_mail(SimpleNamespace(payload={
        "kind": "confirmation", "email": "student@example.com", "reset_path": "",
    }))
    assert mail.call_args_list[0].args[1] == "Reset your StudySpark password"
    assert "https://study.example.test/reset#" in mail.call_args_list[0].args[2]
    assert mail.call_args_list[1].args[1] == "Your StudySpark password was reset"


def test_vercel_requires_persistent_storage_and_sets_https_defaults(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(RuntimeError, match="persistent PostgreSQL"):
        create_app({"SECRET_KEY": "test-only", "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})

    app = create_app({
        "SECRET_KEY": "test-only",
        "SQLALCHEMY_DATABASE_URI": "postgres://student:unused@db.example.test/study",
        "RATELIMIT_STORAGE_URI": "rediss://redis.example.test:6379",
        "RATELIMIT_ENABLED": False,
    })
    assert app.config["SESSION_COOKIE_SECURE"]
    assert app.config["MAX_UPLOAD_BYTES"] == 4 * 1024 * 1024
    assert app.test_client().get("/api/health").json == {"status": "ok"}
    with app.app_context():
        assert db.engine.url.drivername == "postgresql+psycopg"

def test_free_ai_route_cannot_fall_back_to_openai(app, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.services.ai_service import AIUnavailable, generate

    app.config["AI_PROVIDER"] = "openrouter-free"
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setenv("OPENAI_MODEL", "paid-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    client_factory = MagicMock()
    request = client_factory.return_value.__enter__.return_value.responses.create
    request.return_value = SimpleNamespace(status="completed", output_text="Synthetic answer")
    monkeypatch.setattr("app.services.ai_service.OpenAI", client_factory)

    with app.app_context():
        assert generate("Use these notes", "Synthetic notes", max_output_tokens=100) == "Synthetic answer"
        client_factory.assert_called_once_with(
            api_key="test-openrouter-key", timeout=50, max_retries=1, base_url="https://openrouter.ai/api/v1",
        )
        request.assert_called_once_with(
            model="openrouter/free", instructions="Use these notes", input="Synthetic notes",
            max_output_tokens=100, store=False,
        )
        monkeypatch.delenv("OPENROUTER_API_KEY")
        with pytest.raises(AIUnavailable, match="Configure OPENROUTER_API_KEY"):
            generate("Use these notes", "Synthetic notes")
        assert request.call_count == 1
