from datetime import date

from flask import Blueprint, render_template, send_file
from flask_login import current_user, login_required

from app.services.analytics_service import snapshot
from app.services.report_service import text_pdf

analytics = Blueprint("analytics", __name__)


@analytics.get("/analytics")
@login_required
def overview():
    return render_template("analytics.html", stats=snapshot(current_user.id))


@analytics.get("/analytics/report")
@login_required
def report():
    stats = snapshot(current_user.id)
    average = f"{stats['average']}%" if stats["average"] is not None else "No attempts yet"
    lines = [
        f"{current_user.profile.full_name} · {current_user.email}",
        f"Generated {date.today().isoformat()}",
        "",
        f"Uploaded documents: {stats['documents']}",
        f"Saved summaries: {stats['summaries']}",
        f"Submitted quizzes: {stats['attempts']}",
        f"Average quiz score: {average}",
        "",
        "Subject performance",
        *[f"{subject}: {score}%" for subject, score in stats["subjects"].items()],
        "",
        "Recent quiz results",
        *[f"{attempt['date']} · {attempt['title']} · {attempt['score']}%" for attempt in stats["recent_quizzes"]],
        "",
        "Study planner",
        *[f"{status}: {count}" for status, count in stats["statuses"].items()],
    ]
    response = send_file(text_pdf("Learning progress report", "\n".join(lines)), mimetype="application/pdf",
                         as_attachment=True, download_name="studyspark-progress.pdf")
    response.headers["Cache-Control"] = "private, no-store"
    return response
