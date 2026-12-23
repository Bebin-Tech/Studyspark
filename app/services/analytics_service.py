from collections import Counter, defaultdict
from datetime import date, timedelta

from app.extensions import db
from app.models.activity import ActivityLog
from app.models.documents import Document, Subject
from app.models.planner import Task
from app.models.quizzes import Quiz, QuizAttempt
from app.models.summaries import Summary


def snapshot(user_id):
    documents = db.session.scalars(db.select(Document).filter_by(user_id=user_id).order_by(
        Document.created_at.desc(), Document.id.desc()
    )).all()
    summary_dates = db.session.scalars(db.select(Summary.created_at).join(Document).where(
        Document.user_id == user_id
    )).all()
    attempts = db.session.execute(
        db.select(QuizAttempt, Document.id, Document.title, Subject.name)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id).join(Document, Quiz.document_id == Document.id)
        .outerjoin(Subject, Document.subject_id == Subject.id).where(Document.user_id == user_id)
        .order_by(QuizAttempt.created_at, QuizAttempt.id)
    ).all()
    tasks = db.session.scalars(db.select(Task).filter_by(user_id=user_id).order_by(Task.due_date, Task.id)).all()
    today = date.today()
    week = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    month = [today - timedelta(days=offset) for offset in range(29, -1, -1)]
    activity = Counter([document.created_at.date() for document in documents]
                       + [value.date() for value in summary_dates]
                       + [attempt.created_at.date() for attempt, _, _, _ in attempts])
    scores = []
    by_subject = defaultdict(list)
    by_date = defaultdict(list)
    recent = []
    latest_scores = {}
    for attempt, document_id, title, subject in attempts:
        percentage = round(100 * attempt.score / attempt.total, 1)
        scored_on = attempt.created_at.date()
        scores.append(percentage)
        by_subject[subject or "Uncategorized"].append(percentage)
        by_date[scored_on].append(percentage)
        latest_scores[document_id] = percentage
        recent.append({"id": attempt.id, "title": title, "date": scored_on.isoformat(), "score": percentage})
    activity_log = db.session.scalars(db.select(ActivityLog).filter_by(user_id=user_id).order_by(ActivityLog.id.desc()).limit(5)).all()
    statuses = Counter(task.status for task in tasks)
    return {
        "documents": len(documents), "summaries": len(summary_dates), "attempts": len(attempts),
        "average": average(scores), "recent_documents": documents[:5], "recent_quizzes": recent[-5:][::-1],
        "upcoming": [task for task in tasks if task.status != "Completed"][:5],
        "statuses": {name: statuses[name] for name in ("Pending", "In Progress", "Completed")},
        "subjects": {name: average(values) for name, values in sorted(by_subject.items())},
        "week_scores": {day.isoformat(): average(by_date.get(day, ())) for day in week},
        "month_scores": {day.isoformat(): average(by_date.get(day, ())) for day in month},
        "recent_activity": activity_log, "week_activity": {day.isoformat(): activity[day] for day in week},
        "correct_answers": sum(attempt.score for attempt, _, _, _ in attempts),
        "incorrect_answers": sum(attempt.total - attempt.score for attempt, _, _, _ in attempts),
        "recommendation": recommendation(documents, latest_scores),
        "rewards": rewards({attempt.quiz_id for attempt, _, _, _ in attempts}, set(by_date), today),
    }


def average(values):
    return round(sum(values) / len(values), 1) if values else None


def recommendation(documents, latest_scores):
    if not documents:
        return None
    if not latest_scores:
        return {"document": documents[0], "score": None}
    weakest = min(
        (document for document in documents if document.id in latest_scores),
        key=lambda document: latest_scores[document.id],
    )
    return {"document": weakest, "score": latest_scores[weakest.id]}


def rewards(completed_quizzes, active_days, today):
    day = today if today in active_days else today - timedelta(days=1)
    streak = 0
    while day in active_days:
        streak += 1
        day -= timedelta(days=1)
    total = len(completed_quizzes)
    badges = [label for threshold, label in [(1, "First quiz"), (5, "Five quizzes"), (10, "Ten quizzes")]
              if total >= threshold]
    if streak >= 3:
        badges.append("Three-day streak")
    return {"points": total * 10, "streak": streak, "badges": badges}
