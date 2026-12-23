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
