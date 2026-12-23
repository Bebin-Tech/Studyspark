import os
from pathlib import Path
from tempfile import gettempdir

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, session, url_for
from flask_login import current_user, logout_user
from sqlalchemy import event
from sqlalchemy.engine import make_url
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, limiter, login, migrate


def create_app(test_config=None):
    load_dotenv()
    hosted = os.getenv("VERCEL") == "1"
    instance = str(Path(gettempdir()) / "studyspark") if hosted else None
    reset_base_url = os.getenv("RESET_BASE_URL", "")
    rate_limit_storage = os.getenv("RATELIMIT_STORAGE_URI")
    if hosted:
        deployment_host = os.getenv("VERCEL_URL")
        if deployment_host and not reset_base_url:
            reset_base_url = f"https://{deployment_host}"
        rate_limit_storage = rate_limit_storage or os.getenv("REDIS_URL") or os.getenv("KV_URL")
    app = Flask(__name__, instance_path=instance, instance_relative_config=True)
    app.config.from_object("config.Config")
    app.config.from_mapping(
        RESET_BASE_URL=reset_base_url,
        SMTP_HOST=os.getenv("SMTP_HOST", ""),
        SMTP_PORT=os.getenv("SMTP_PORT", "587"),
        SMTP_SECURITY=os.getenv("SMTP_SECURITY", "starttls"),
        SMTP_USERNAME=os.getenv("SMTP_USERNAME", ""),
        SMTP_PASSWORD=os.getenv("SMTP_PASSWORD", ""),
        SMTP_FROM=os.getenv("SMTP_FROM", ""),
        AI_PROVIDER=os.getenv("AI_PROVIDER", "openai"),
        VERCEL_HOSTED=hosted,
        RATELIMIT_STORAGE_URI=rate_limit_storage or "memory://",
        RATELIMIT_KEY_PREFIX="production" if hosted and os.getenv("VERCEL_ENV") == "production" else "",
        MAX_UPLOAD_BYTES=4 * 1024 * 1024 if hosted else 12 * 1024 * 1024,
    )
    if test_config is not None:
        app.config.update(test_config)
    if not app.secret_key:
        raise RuntimeError("Set SECRET_KEY in .env before starting StudySpark.")
    app.config["AI_PROVIDER_LABEL"] = {
        "openai": "OpenAI",
        "openrouter-free": "OpenRouter and its free model provider",
    }.get(app.config["AI_PROVIDER"], "the configured AI provider")
    database = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if database.drivername in {"postgres", "postgresql"}:
        database = database.set(drivername="postgresql+psycopg")
        app.config["SQLALCHEMY_DATABASE_URI"] = database
    if hosted:
        if database.get_backend_name() != "postgresql":
            raise RuntimeError("Vercel requires a persistent PostgreSQL DATABASE_URL.")
        if not app.config["RATELIMIT_STORAGE_URI"].startswith(("redis://", "rediss://")):
            raise RuntimeError("Vercel requires a shared Redis RATELIMIT_STORAGE_URI.")
        app.config.update(
            SESSION_COOKIE_SECURE=True,
            MAX_CONTENT_LENGTH=4_500_000,
            SQLALCHEMY_ENGINE_OPTIONS={"pool_size": 3, "max_overflow": 2, "pool_pre_ping": True},
        )
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    with app.app_context():
        engine = db.engine
        if engine.dialect.name == "sqlite":
            event.listen(engine, "connect", enable_sqlite_foreign_keys)
    migrate.init_app(app, db)
    login.init_app(app)
    login.login_view = "auth.sign_in"
    csrf.init_app(app)
    limiter.init_app(app)

    from app.routes.auth import auth
    from app.routes.dashboard import dashboard
    app.register_blueprint(auth)
    app.register_blueprint(dashboard)
    from app.routes.documents import documents
    app.register_blueprint(documents)
    from app.routes.summaries import summaries
    app.register_blueprint(summaries)
    from app.routes.quizzes import quizzes
    app.register_blueprint(quizzes)
    from app.routes.assistant import assistant
    app.register_blueprint(assistant)
    from app.routes.planner import planner
    app.register_blueprint(planner)
    from app.routes.analytics import analytics
    app.register_blueprint(analytics)
    from app.routes.study import study
    app.register_blueprint(study)

    @app.before_request
    def invalidate_reset_sessions():
        if current_user.is_authenticated and session.get("password_version") != current_user.reset_version:
            logout_user()
            session.clear()

    @app.get("/")
    def index():
        return redirect(url_for("dashboard.home" if current_user.is_authenticated else "auth.sign_in"))

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        # Flask-WTF validates the referrer on HTTPS form submissions.
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "object-src 'none'; base-uri 'none'; form-action 'self'"
        )
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "private, no-store"
        return response

    return app


def enable_sqlite_foreign_keys(connection, _):
    connection.execute("PRAGMA foreign_keys=ON")
