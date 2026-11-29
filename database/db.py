import os
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv


# Load the project's .env explicitly.
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable is required.")


_connection_pool = None


def _get_connection_pool():
    global _connection_pool

    if _connection_pool is None:
        _connection_pool = pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=10,
            dsn=DATABASE_URL
        )

    return _connection_pool


def _discard_connection(connection):
    """Remove a broken connection from the pool."""
    try:
        _get_connection_pool().putconn(connection, close=True)
    except Exception:
        try:
            connection.close()
        except Exception:
            pass


def get_db():
    """Get a healthy connection, retrying once if a pooled connection is stale."""

    connection_pool = _get_connection_pool()
    last_error = None

    for attempt in range(2):
        connection = None

        try:
            connection = connection_pool.getconn()

            if connection.closed:
                raise psycopg2.InterfaceError(
                    "Connection was already closed."
                )

            # Check whether Neon is actually responding.
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")

            connection.commit()

            return PooledConnection(connection)

        except Exception as exc:
            last_error = exc

            if connection is not None:
                _discard_connection(connection)

            if attempt == 1:
                raise last_error


class PooledConnection:

    def __init__(self, connection):
        self.connection = connection
        self.broken = False

    def cursor(self):
        return self.connection.cursor(
            cursor_factory=RealDictCursor
        )

    def commit(self):
        try:
            self.connection.commit()
        except Exception:
            self.broken = True
            raise

    def rollback(self):
        try:
            if not self.connection.closed:
                self.connection.rollback()
        except Exception:
            self.broken = True
            raise

    def close(self, discard=False):
        if self.connection is None:
            return

        connection = self.connection
        self.connection = None

        should_discard = (
            discard
            or self.broken
            or bool(connection.closed)
        )

        try:
            if should_discard:
                _discard_connection(connection)
            else:
                _get_connection_pool().putconn(connection)

        except Exception:
            try:
                connection.close()
            except Exception:
                pass

    def __getattr__(self, name):
        if self.connection is None:
            raise psycopg2.InterfaceError(
                "Database connection is no longer available."
            )

        return getattr(self.connection, name)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        discard = False

        if exc_type:
            try:
                self.rollback()
            except Exception:
                discard = True

        self.close(discard=discard)


@contextmanager
def db_cursor():

    db = get_db()
    cursor = None
    discard = False

    try:
        cursor = db.cursor()

        yield cursor

        db.commit()

    except Exception:
        try:
            db.rollback()
        except Exception:
            discard = True

        raise

    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                discard = True

        db.close(discard=discard)


def init_db():

    schema_path = Path(__file__).with_name("schema.sql")

    schema = schema_path.read_text(
        encoding="utf-8"
    )

    with db_cursor() as cursor:
        cursor.execute(schema)
