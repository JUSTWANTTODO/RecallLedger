import json
import sqlite3
from typing import List, Optional

from app.memory.domain import Fact, FactStatus
from app.memory.ports import MemoryRepository


class SQLiteMemoryRepository(MemoryRepository):
    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        # Keep a persistent connection for :memory: or just use it generally
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    id TEXT PRIMARY KEY,
                    subject TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    object TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    superseded_by TEXT
                )
                """
            )

    def _row_to_fact(self, row: sqlite3.Row) -> Fact:
        data = dict(row)
        metadata_dict = json.loads(data["metadata"])
        return Fact(
            id=data["id"],
            subject=data["subject"],
            predicate=data["predicate"],
            object_=data["object"],
            status=FactStatus(data["status"]),
            metadata=metadata_dict,
            superseded_by=data["superseded_by"],
        )

    def save(self, fact: Fact) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO facts (id, subject, predicate, object, status, metadata, superseded_by)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fact.id,
                    fact.subject,
                    fact.predicate,
                    fact.object_,
                    fact.status.value,
                    fact.metadata.model_dump_json(),
                    fact.superseded_by,
                ),
            )

    def get_by_id(self, fact_id: str) -> Optional[Fact]:
        cursor = self._conn.execute("SELECT * FROM facts WHERE id = ?", (fact_id,))
        row = cursor.fetchone()
        if row:
            return self._row_to_fact(row)
        return None

    def update(self, fact: Fact) -> None:
        with self._conn:
            self._conn.execute(
                """
                UPDATE facts
                SET subject = ?, predicate = ?, object = ?, status = ?, metadata = ?, superseded_by = ?
                WHERE id = ?
                """,
                (
                    fact.subject,
                    fact.predicate,
                    fact.object_,
                    fact.status.value,
                    fact.metadata.model_dump_json(),
                    fact.superseded_by,
                    fact.id,
                ),
            )

    def get_all_by_status(self, status: FactStatus = FactStatus.ACTIVE) -> List[Fact]:
        cursor = self._conn.execute("SELECT * FROM facts WHERE status = ?", (status.value,))
        return [self._row_to_fact(row) for row in cursor.fetchall()]

    def get_history(self, fact_id: str) -> List[Fact]:
        history = []
        current_id = fact_id
        
        while current_id:
            cursor = self._conn.execute("SELECT * FROM facts WHERE id = ?", (current_id,))
            row = cursor.fetchone()
            if not row:
                break
            fact = self._row_to_fact(row)
            history.append(fact)
            current_id = fact.superseded_by
                
        return history

    def purge_by_subject(self, subject: str) -> int:
        """Purges (marks FORGOTTEN) facts matching subject for GDPR compliance."""
        with self._conn:
            cursor = self._conn.execute(
                "UPDATE facts SET status = ? WHERE LOWER(subject) = LOWER(?)",
                (FactStatus.FORGOTTEN.value, subject.strip()),
            )
            return cursor.rowcount
