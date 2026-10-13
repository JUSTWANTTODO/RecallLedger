import os
import sqlite3
import tempfile
import pytest

from recallledger.domain import Fact, FactStatus, Scope
from recallledger.repository import SQLiteMemoryRepository


def test_sqlite_schema_version_and_migrations():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test_schema.db")
        repo = SQLiteMemoryRepository(db_path=db_path)

        # Check PRAGMA user_version
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("PRAGMA user_version;")
        ver = cur.fetchone()[0]
        assert ver == 1

        # Check schema_migrations table
        cur.execute("SELECT version, description FROM schema_migrations;")
        migrations = cur.fetchall()
        assert len(migrations) == 1
        assert migrations[0][0] == 1
        conn.close()
        repo.close()


def test_sqlite_persistence_across_reopen():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test_reopen.db")
        scope = Scope(user_id="persisted_user")

        # 1. Open first connection, store a fact
        repo1 = SQLiteMemoryRepository(db_path=db_path)
        fact = Fact(
            subject="Alice",
            predicate="lives in",
            object_="Zurich",
            status=FactStatus.ACTIVE,
            scope=scope,
        )
        repo1.save(fact)
        repo1.close()

        # 2. Re-open second connection, verify fact is present
        repo2 = SQLiteMemoryRepository(db_path=db_path)
        retrieved = repo2.get_by_id(fact.id)
        assert retrieved is not None
        assert retrieved.subject == "Alice"
        assert retrieved.predicate == "lives in"
        assert retrieved.object_ == "Zurich"
        assert retrieved.scope.user_id == "persisted_user"
        repo2.close()


def test_sqlite_doctor_diagnostics():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test_doctor.db")
        repo = SQLiteMemoryRepository(db_path=db_path)
        diag = repo.doctor()
        repo.close()

        assert diag["status"] == "HEALTHY"
        assert diag["backend"] == "SQLite"
        assert diag["schema_version"] == 1
        assert diag["integrity_check"] == "ok"
        assert diag["foreign_keys"] == "ON"
        assert "facts" in diag["tables"]
        assert "evidence_items" in diag["tables"]
