from flask import current_app, request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

db = SQLAlchemy()
migrate = Migrate()
login = LoginManager()
csrf = CSRFProtect()


def client_address():
    if current_app.config["VERCEL_HOSTED"]:
        return request.headers.get("x-vercel-forwarded-for") or get_remote_address()
    return get_remote_address()


limiter = Limiter(client_address)
