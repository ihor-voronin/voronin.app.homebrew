"""`PostgresUserStore` and `PostgresSessionStore` against a real PostgreSQL 18 (`pytest -m integration`), as the
app role."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from conftest import Postgres

from homebrew.db import migrate as migrations
from homebrew.identity.domain.session import Session, token_hash
from homebrew.identity.domain.user import User
from homebrew.identity.infrastructure.postgres_identity import PostgresSessionStore, PostgresUserStore

pytestmark = pytest.mark.integration

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


@pytest.fixture
def stores(pg: Postgres) -> tuple[PostgresUserStore, PostgresSessionStore]:
    with psycopg.connect(pg.owner_url, autocommit=True) as connection:
        migrations.migrate(connection)

    def connect() -> psycopg.Connection:
        return psycopg.connect(pg.app_url)

    return PostgresUserStore(connect), PostgresSessionStore(connect)


def session(token: str, sub: str = "sub-1", sid: str | None = "sid-1", expires_at: datetime = NOW) -> Session:
    return Session(token_hash(token), sub, sid, f"id-token-{token}", expires_at + timedelta(days=30))


def test_user_upsert(stores) -> None:
    users, _ = stores
    assert users.get("sub-1") is None

    users.upsert(User("sub-1", "Ігор", None))
    users.upsert(User("sub-1", "Ігор В.", "https://id.example/p.png"))

    assert users.get("sub-1") == User("sub-1", "Ігор В.", "https://id.example/p.png")
    users.delete("sub-1")
    assert users.get("sub-1") is None


def test_session_round_trip_and_expiry(stores) -> None:
    users, sessions = stores
    users.upsert(User("sub-1", "Ігор", None))
    sessions.add(session("a"))

    found = sessions.find(token_hash("a"), NOW)
    assert found == session("a")
    assert isinstance(found.token_hash, bytes)
    assert sessions.find(token_hash("b"), NOW) is None
    assert sessions.find(token_hash("a"), NOW + timedelta(days=30)) is None  # expired
    assert sessions.delete_expired(NOW + timedelta(days=30)) == 1
    assert sessions.find(token_hash("a"), NOW) is None


def test_pop(stores) -> None:
    users, sessions = stores
    users.upsert(User("sub-1", "Ігор", None))
    sessions.add(session("a"))

    assert sessions.pop(token_hash("a")) == session("a")
    assert sessions.pop(token_hash("a")) is None


def test_logout_sid_and_sub(stores) -> None:
    users, sessions = stores
    users.upsert(User("sub-1", "Ігор", None))
    users.upsert(User("sub-2", "Інша", None))
    sessions.add(session("a", sid="sid-1"))
    sessions.add(session("b", sid="sid-1"))
    sessions.add(session("c", sid="sid-2"))
    sessions.add(session("d", sub="sub-2", sid="sid-3"))

    assert sessions.delete_by_sid("sid-1") == 2
    assert sessions.find(token_hash("c"), NOW) is not None
    assert sessions.delete_by_sub("sub-1") == 1
    assert sessions.find(token_hash("d"), NOW) is not None


def test_merge_moves_sessions_then_deletes_the_old_user(stores, pg: Postgres) -> None:
    users, sessions = stores
    users.upsert(User("old-1", "Старий", None))
    users.upsert(User("sub-1", "Ігор", None))
    sessions.add(session("a", sub="old-1"))
    with psycopg.connect(pg.app_url) as connection:
        connection.execute(
            "INSERT INTO entries (id, author_sub, category, draft) VALUES ('hb-aaaaaaaaaa', 'old-1', 'spell', '{}')"
        )

    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        users.delete("old-1")  # entries still point at it: other contexts move first
    with psycopg.connect(pg.app_url) as connection:
        connection.execute("UPDATE entries SET author_sub = 'sub-1'")
    assert sessions.move("old-1", "sub-1") == 1
    users.delete("old-1")

    assert sessions.find(token_hash("a"), NOW).sub == "sub-1"
    assert users.get("old-1") is None
