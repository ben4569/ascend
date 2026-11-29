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


class FakeGoogle:
    def __init__(self, userinfo):
        self.userinfo = userinfo

    def authorize_access_token(self):
        return {"userinfo": self.userinfo}


class FakeCursor:
    def __init__(self, identity=None, existing_user=None):
        self.identity = identity
        self.existing_user = existing_user
        self.identity_reads = 0
        self.pending_row = None
        self.user_insert = None
        self.identity_insert = None
        self.advisory_lock_count = 0

    def execute(self, query, params=None):
        sql = " ".join(query.split())
        self.pending_row = None

        if "pg_advisory_xact_lock" in sql:
            self.advisory_lock_count += 1

        elif "FROM auth_identities" in sql:
            self.identity_reads += 1
            self.pending_row = self.identity

        elif "FROM users" in sql and sql.startswith("SELECT"):
            self.pending_row = self.existing_user

        elif "INSERT INTO users" in sql:
            self.user_insert = params
            self.pending_row = {"id": 501}

        elif "INSERT INTO auth_identities" in sql:
            self.identity_insert = params

    def fetchone(self):
        return self.pending_row


@contextmanager
def fake_db_cursor(cursor):
    yield cursor


def make_client(monkeypatch, userinfo, cursor=None):
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    fake_google = FakeGoogle(userinfo)

    monkeypatch.setattr(
        auth_routes.oauth,
        "create_client",
        lambda name: fake_google if name == "google" else None,
    )

    if cursor is not None:
        monkeypatch.setattr(
            auth_routes,
            "db_cursor",
            lambda: fake_db_cursor(cursor),
        )

    return app.test_client()


def test_existing_google_identity_logs_into_linked_account(monkeypatch):
    cursor = FakeCursor(identity={"user_id": 42})

    client = make_client(
        monkeypatch,
        {
            "sub": "google-sub-42",
            "email": "person@example.com",
            "email_verified": True,
        },
        cursor,
    )

    response = client.get("/auth/google/callback")

    assert response.status_code == 302
    assert response.location.endswith("/onboarding")
    assert cursor.identity_reads == 1
    assert cursor.user_insert is None
    assert cursor.identity_insert is None

    with client.session_transaction() as session:
        assert session["user_id"] == 42
        assert session.permanent is True


def test_existing_password_account_is_not_auto_linked(monkeypatch):
    cursor = FakeCursor(existing_user={"id": 77})

    client = make_client(
        monkeypatch,
        {
            "sub": "new-google-sub",
            "email": "existing@example.com",
            "email_verified": True,
        },
        cursor,
    )

    response = client.get("/auth/google/callback")

    assert response.status_code == 409
    assert b"Log in with your password first" in response.data
    assert cursor.user_insert is None
    assert cursor.identity_insert is None
    assert cursor.advisory_lock_count == 2


def test_new_google_account_gets_deterministic_username(monkeypatch):
    cursor = FakeCursor()

    client = make_client(
        monkeypatch,
        {
            "sub": "stable-google-sub-123",
            "email": "Same.Name@example.com",
            "email_verified": True,
        },
        cursor,
    )

    response = client.get("/auth/google/callback")

    assert response.status_code == 302
    assert cursor.user_insert is not None

    username, email = cursor.user_insert

    assert username.startswith("samename")
    assert len(username) <= 50
    assert email == "same.name@example.com"
    assert cursor.identity_insert == (
        501,
        "google",
        "stable-google-sub-123",
    )
    assert cursor.advisory_lock_count == 2

    with client.session_transaction() as session:
        assert session["user_id"] == 501
        assert session.permanent is True


def test_different_google_subjects_get_different_usernames(monkeypatch):
    usernames = []

    for subject in ("google-sub-A", "google-sub-B"):
        cursor = FakeCursor()

        client = make_client(
            monkeypatch,
            {
                "sub": subject,
                "email": "sameprefix@example.com",
                "email_verified": True,
            },
            cursor,
        )

        response = client.get("/auth/google/callback")

        assert response.status_code == 302
        usernames.append(cursor.user_insert[0])

    assert usernames[0] != usernames[1]


@pytest.mark.parametrize(
    ("userinfo", "expected_status"),
    [
        (None, 400),
        ({"email": "person@example.com", "email_verified": True}, 400),
        (
            {
                "sub": "subject",
                "email": "person@example.com",
                "email_verified": False,
            },
            403,
        ),
        ({"sub": "subject", "email_verified": True}, 400),
    ],
)
def test_invalid_google_claims_are_rejected(
    monkeypatch,
    userinfo,
    expected_status,
):
    client = make_client(monkeypatch, userinfo)

    response = client.get("/auth/google/callback")

    assert response.status_code == expected_status
