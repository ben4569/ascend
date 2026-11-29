import os
from contextlib import contextmanager

os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-only-secret-key-for-ascend-tests-2026"
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://postgres:password@localhost:5432/ascend",
)
os.environ["AUTO_INIT_DB"] = "0"

import pytest

import routes.auth as auth_routes
from app import create_app


class FakeCursor:
    def __init__(self, user=None):
        self.user = user
        self.pending_row = None
        self.queries = []

    def execute(self, query, params=None):
        sql = " ".join(query.split())
        self.queries.append((sql, params))

        if sql.startswith("SELECT") and "FROM users" in sql:
            self.pending_row = self.user
        else:
            self.pending_row = None

    def fetchone(self):
        return self.pending_row


@contextmanager
def fake_db_cursor(cursor):
    yield cursor


def make_client(monkeypatch, user=None):
    app = create_app()
    app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        RATELIMIT_ENABLED=False,
    )

    cursor = FakeCursor(user)

    monkeypatch.setattr(
        auth_routes,
        "db_cursor",
        lambda: fake_db_cursor(cursor),
    )

    return app.test_client(), cursor


def login(client):
    return client.post(
        "/auth/login",
        json={
            "email": " PERSON@EXAMPLE.COM ",
            "password": "correct-test-password",
        },
    )


def test_nonexistent_account_uses_dummy_verification(monkeypatch):
    client, _ = make_client(monkeypatch)

    calls = []

    monkeypatch.setattr(
        auth_routes,
        "verify_password",
        lambda password, password_hash: calls.append(
            (password, password_hash)
        ) or False,
    )

    response = login(client)

    assert response.status_code == 401
    assert response.json == {
        "error": "Invalid email or password"
    }
    assert len(calls) == 1
    assert calls[0][1] == auth_routes.DUMMY_PASSWORD_HASH


def test_google_only_account_uses_dummy_verification(monkeypatch):
    user = {
        "id": 42,
        "email": "person@example.com",
        "password_hash": None,
        "email_verified": True,
    }

    client, _ = make_client(monkeypatch, user)

    calls = []

    monkeypatch.setattr(
        auth_routes,
        "verify_password",
        lambda password, password_hash: calls.append(
            password_hash
        ) or False,
    )

    response = login(client)

    assert response.status_code == 401
    assert response.json["error"] == "Invalid email or password"
    assert calls == [auth_routes.DUMMY_PASSWORD_HASH]


def test_wrong_password_returns_generic_error(monkeypatch):
    user = {
        "id": 42,
        "email": "person@example.com",
        "password_hash": "existing-hash",
        "email_verified": True,
    }

    client, _ = make_client(monkeypatch, user)

    monkeypatch.setattr(
        auth_routes,
        "verify_password",
        lambda password, password_hash: False,
    )

    response = login(client)

    assert response.status_code == 401
    assert response.json == {
        "error": "Invalid email or password"
    }


def test_unverified_account_returns_generic_error(monkeypatch):
    user = {
        "id": 42,
        "email": "person@example.com",
        "password_hash": "existing-hash",
        "email_verified": False,
    }

    client, _ = make_client(monkeypatch, user)

    monkeypatch.setattr(
        auth_routes,
        "verify_password",
        lambda password, password_hash: True,
    )

    response = login(client)

    assert response.status_code == 401
    assert response.json == {
        "error": "Invalid email or password"
    }


def test_successful_login_sets_permanent_session(monkeypatch):
    user = {
        "id": 42,
        "email": "person@example.com",
        "password_hash": "existing-hash",
        "email_verified": True,
    }

    client, _ = make_client(monkeypatch, user)

    monkeypatch.setattr(
        auth_routes,
        "verify_password",
        lambda password, password_hash: True,
    )
    monkeypatch.setattr(
        auth_routes,
        "password_needs_rehash",
        lambda password_hash: False,
    )

    response = login(client)

    assert response.status_code == 200
    assert response.json["message"] == "Logged in"
    assert response.json["user"]["id"] == 42

    with client.session_transaction() as session:
        assert session["user_id"] == 42
        assert session.permanent is True


def test_successful_login_upgrades_outdated_hash(monkeypatch):
    user = {
        "id": 42,
        "email": "person@example.com",
        "password_hash": "old-hash",
        "email_verified": True,
    }

    client, cursor = make_client(monkeypatch, user)

    monkeypatch.setattr(
        auth_routes,
        "verify_password",
        lambda password, password_hash: True,
    )
    monkeypatch.setattr(
        auth_routes,
        "password_needs_rehash",
        lambda password_hash: True,
    )
    monkeypatch.setattr(
        auth_routes,
        "hash_password",
        lambda password: "new-upgraded-hash",
    )

    response = login(client)

    assert response.status_code == 200

    update_queries = [
        (query, params)
        for query, params in cursor.queries
        if query.startswith("UPDATE users")
    ]

    assert len(update_queries) == 1
    assert update_queries[0][1] == (
        "new-upgraded-hash",
        42,
        "old-hash",
    )


def test_account_rate_limit_key_normalizes_email():
    app = create_app()
    app.config["TESTING"] = True

    with app.test_request_context(
        "/auth/login",
        method="POST",
        json={"email": "User@Example.com"},
    ):
        first_key = auth_routes.login_account_rate_limit_key()

    with app.test_request_context(
        "/auth/login",
        method="POST",
        json={"email": "user@example.com"},
    ):
        second_key = auth_routes.login_account_rate_limit_key()

    assert first_key == second_key


def test_account_rate_limit_key_differs_between_emails():
    app = create_app()
    app.config["TESTING"] = True

    with app.test_request_context(
        "/auth/login",
        method="POST",
        json={"email": "first@example.com"},
    ):
        first_key = auth_routes.login_account_rate_limit_key()

    with app.test_request_context(
        "/auth/login",
        method="POST",
        json={"email": "second@example.com"},
    ):
        second_key = auth_routes.login_account_rate_limit_key()

    assert first_key != second_key


def test_account_rate_limit_key_does_not_expose_email():
    app = create_app()
    app.config["TESTING"] = True
    email = "private@example.com"

    with app.test_request_context(
        "/auth/login",
        method="POST",
        json={"email": email},
    ):
        key = auth_routes.login_account_rate_limit_key()

    assert email not in key
    assert key.startswith("login-account:")


def test_account_rate_limit_key_handles_missing_email(monkeypatch):
    app = create_app()
    app.config["TESTING"] = True

    monkeypatch.setattr(
        auth_routes,
        "get_remote_address",
        lambda: "127.0.0.1",
    )

    with app.test_request_context(
        "/auth/login",
        method="POST",
        json={},
    ):
        key = auth_routes.login_account_rate_limit_key()

    assert key == "invalid-login:127.0.0.1"
