from flask import Blueprint, current_app, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from email_validator import EmailNotValidError, validate_email
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, limiter
from app.models import User, UserProfile
from app.services.mail_service import enqueue, mail_ready, publish_password_mail, send_mail

auth = Blueprint("auth", __name__)
DUMMY_HASH = generate_password_hash("unused-password")


def reset_serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="studyspark-password-reset")


def issue_reset_token(user):
    return reset_serializer().dumps([user.id, user.reset_version])


def deliver_reset(email, reset_path):
    user = db.session.scalar(db.select(User).filter_by(email=email))
    if user is None:
        return
    token = issue_reset_token(user)
    link = f"{current_app.config['RESET_BASE_URL'].rstrip('/')}{reset_path}#{token}"
    send_mail(email, "Reset your StudySpark password",
              f"Open this link within 30 minutes to set a new password:\n\n{link}\n\n"
              "If you did not request a reset, you can ignore this email.")


def deliver_password_mail(kind, email, reset_path):
    if kind == "reset":
        deliver_reset(email, reset_path)
    elif kind == "confirmation":
        send_mail(email, "Your StudySpark password was reset",
                  "Your StudySpark password was changed. If you did not make this change, request a new password reset.")
    else:
        raise ValueError("Unknown password mail job.")


def queue_password_mail(kind, email, reset_path=""):
    if current_app.config["VERCEL_HOSTED"]:
        return publish_password_mail(kind, email, reset_path)
    return enqueue(deliver_password_mail, kind, email, reset_path)


@auth.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("6/minute", methods=["POST"])
@limiter.limit("3/hour", key_func=lambda: request.form.get("email", "").strip().casefold()[:254],
               methods=["POST"])
def forgot_password():
    if request.method == "GET":
        return render_template("account.html", mode="forgot")
    try:
        email = validate_email(request.form.get("email", ""), check_deliverability=False).normalized.casefold()
    except EmailNotValidError:
        return render_template("account.html", mode="forgot", error="Enter a valid email address."), 400
    if not mail_ready() or not queue_password_mail("reset", email, url_for("auth.reset")):
        return render_template("account.html", mode="forgot", error="Password reset email is temporarily unavailable."), 503
    return render_template("account.html", mode="forgot",
                           notice="If an account uses that email address, a reset link will be sent.")


@auth.route("/register", methods=["GET", "POST"])
@limiter.limit("10/minute", methods=["POST"])
def register():
    if request.method == "GET":
        return render_template("account.html", mode="register")
    name = request.form.get("full_name", "").strip()
    password = request.form.get("password", "")
    try:
        email = validate_email(request.form.get("email", ""), check_deliverability=False).normalized.casefold()
    except EmailNotValidError:
        return render_template("account.html", mode="register", error="Enter a valid email address."), 400
    if not 1 <= len(name) <= 120 or not 12 <= len(password) <= 128 or password != request.form.get("confirm_password"):
        return render_template("account.html", mode="register", error="Enter a name and matching passwords of 12 to 128 characters."), 400
    db.session.add(User(email=email, password_hash=generate_password_hash(password), profile=UserProfile(full_name=name)))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return render_template("account.html", mode="register", error="This email is already registered."), 409
    return redirect(url_for("auth.sign_in"), code=303)


@auth.route("/login", methods=["GET", "POST"])
@limiter.limit("10/minute", methods=["POST"])
def sign_in():
    if request.method == "GET":
        return render_template("account.html", mode="login")
    email = request.form.get("email", "").strip().casefold()
    password = request.form.get("password", "")
    user = db.session.scalar(db.select(User).filter_by(email=email))
    if len(password) > 128 or not check_password_hash(user.password_hash if user else DUMMY_HASH, password) or user is None:
        return render_template("account.html", mode="login", error="Invalid email or password."), 401
    session.clear()
    login_user(user)
    session["password_version"] = user.reset_version
    return redirect(url_for("dashboard.home"), code=303)


@auth.post("/logout")
@login_required
def sign_out():
    logout_user()
    session.clear()
    return redirect(url_for("auth.sign_in"), code=303)


@auth.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        if not 1 <= len(name) <= 120:
            return render_template("account.html", mode="profile", error="Enter a name of up to 120 characters."), 400
        current_user.profile.full_name = name
        db.session.commit()
        return redirect(url_for("auth.profile"), code=303)
    return render_template("account.html", mode="profile")


@auth.route("/reset/<token>", methods=["GET", "POST"])
@auth.route("/reset", defaults={"token": None}, methods=["GET", "POST"])
@limiter.limit("10/minute")
def reset(token):
    email_link = token is None
    if email_link and request.method == "GET":
        return render_template("account.html", mode="reset", email_link=True)
    token = token or request.form.get("reset_token", "")
    try:
        user_id, version = reset_serializer().loads(token, max_age=1800)
    except BadSignature:
        return "This reset link is invalid or expired.", 400
    user = db.session.get(User, user_id)
    if user is None or user.reset_version != version:
        return "This reset link is invalid or expired.", 400
    if request.method == "GET":
        return render_template("account.html", mode="reset")
    password = request.form.get("password", "")
    if not 12 <= len(password) <= 128 or password != request.form.get("confirm_password"):
        return render_template("account.html", mode="reset", error="Enter matching passwords of 12 to 128 characters.",
                               email_link=email_link, reset_token=token), 400
    changed = db.session.execute(db.update(User).where(User.id == user_id, User.reset_version == version).values(
        password_hash=generate_password_hash(password), reset_version=version + 1
    )).rowcount
    db.session.commit()
    if not changed:
        return "This reset link is invalid or expired.", 400
    if mail_ready():
        queue_password_mail("confirmation", user.email)
    session.clear()
    return redirect(url_for("auth.sign_in"), code=303)
