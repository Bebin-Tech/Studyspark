import calendar
from collections import Counter
from datetime import date, timedelta

from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.models.activity import record_activity
from app.extensions import db
from app.models.planner import Task

planner = Blueprint("planner", __name__)
PRIORITIES = ("Low", "Medium", "High")
STATUSES = ("Pending", "In Progress", "Completed")


def tasks():
    return db.select(Task).filter_by(user_id=current_user.id)


def read_task():
    title = request.form.get("title", "").strip()
    priority = request.form.get("priority")
    status = request.form.get("status")
    try:
        due = date.fromisoformat(request.form.get("due_date", ""))
    except ValueError:
        return None
    if not 1 <= len(title) <= 160 or priority not in PRIORITIES or status not in STATUSES:
        return None
    return {"title": title, "priority": priority, "status": status, "due_date": due}


@planner.route("/planner", methods=["GET", "POST"])
@login_required
def index():
    error = None
    if request.method == "POST":
        values = read_task()
        if values:
            db.session.add(Task(user_id=current_user.id, **values))
            record_activity(current_user.id, "task_added")
            db.session.commit()
            return redirect(url_for("planner.index"), code=303)
        error = "Enter a valid title, due date, priority, and status."

    today = date.today()
    view = request.args.get("view", "upcoming")
    try:
        selected = date.fromisoformat(request.args.get("date", today.isoformat()))
        if not 2 <= selected.year <= 9998:
            raise ValueError()
    except ValueError:
        abort(400)
    all_tasks = db.session.scalars(tasks().order_by(Task.due_date, Task.id)).all()
    weeks = []
    if view == "day":
        displayed = [task for task in all_tasks if task.due_date == selected]
    elif view == "week":
        start = selected - timedelta(days=selected.weekday())
        displayed = [task for task in all_tasks if start <= task.due_date < start + timedelta(days=7)]
    elif view == "calendar":
        displayed = [task for task in all_tasks if (task.due_date.year, task.due_date.month) == (selected.year, selected.month)]
        weeks = calendar.Calendar().monthdatescalendar(selected.year, selected.month)
    else:
        displayed = all_tasks
    return render_template("planner.html", listed=displayed, counts=Counter(t.status for t in all_tasks),
                           today=today, selected=selected, view=view, weeks=weeks,
                           per_day=Counter(t.due_date for t in displayed),
                           statuses=STATUSES, priorities=PRIORITIES, error=error), 400 if error else 200


@planner.route("/planner/<int:task_id>", methods=["GET", "POST"])
@login_required
def edit(task_id):
    task = db.one_or_404(tasks().where(Task.id == task_id))
    if request.method == "POST":
        values = read_task()
        if values is None:
            return render_template("task.html", task=task, statuses=STATUSES, priorities=PRIORITIES,
                                   error="Enter a valid title, due date, priority, and status."), 400
        for key, value in values.items():
            setattr(task, key, value)
        db.session.commit()
        return redirect(url_for("planner.index"), code=303)
    return render_template("task.html", task=task, statuses=STATUSES, priorities=PRIORITIES)


@planner.post("/planner/<int:task_id>/delete")
@login_required
def delete(task_id):
    db.session.delete(db.one_or_404(tasks().where(Task.id == task_id)))
    db.session.commit()
    return redirect(url_for("planner.index"), code=303)
