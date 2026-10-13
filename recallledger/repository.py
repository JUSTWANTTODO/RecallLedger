import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from recallledger.domain import (
    AuditTombstone,
    ClaimModality,
    ClaimStatus,
    ClaimType,
    EvidenceItem,
    EvidenceLink,
    EvidenceLinkType,
    Fact,
    FactMetadata,
    FactStatus,
    InspectionResult,
    Scope,
    TemporalInterval,
)
from recallledger.ports import MemoryRepository


class SQLiteMemoryRepository(MemoryRepository):
    """
    Production-grade SQLite persistence adapter for RecallLedger.
    Provides canonical storage, bitemporal transaction indexing, schema migrations,
    integrity diagnostics, and privacy purge tombstones.
    """

    SCHEMA_VERSION = 1

    def __init__(self, db_path: str = "./recallledger.db"):
        self.db_path = db_path
        if self.db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._init_db()

    def _init_db(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL,
                    description TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT DEFAULT 'default_tenant',
                    user_id TEXT DEFAULT 'default_user',
                    namespace TEXT DEFAULT 'default',
                    subject TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    object TEXT NOT NULL,
                    status TEXT NOT NULL,
                    modality TEXT DEFAULT 'fact',
                    claim_type TEXT DEFAULT 'user_reported',
                    valid_from TEXT,
                    valid_to TEXT,
                    system_from TEXT,
                    system_to TEXT,
                    recorded_at TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    superseded_by TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_tombstones (
                    claim_id TEXT PRIMARY KEY,
                    purged_at TEXT NOT NULL,
                    audit_hash TEXT NOT NULL,
                    content_cleared INTEGER DEFAULT 1
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence_items (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT DEFAULT 'default_tenant',
                    user_id TEXT DEFAULT 'default_user',
                    namespace TEXT DEFAULT 'default',
                    turn_id TEXT NOT NULL,
                    content TEXT NOT NULL,
                    speaker TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    content_hash TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence_links (
                    claim_id TEXT NOT NULL,
                    evidence_id TEXT NOT NULL,
                    link_type TEXT NOT NULL,
                    PRIMARY KEY (claim_id, evidence_id)
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_facts_scope ON facts(tenant_id, user_id, namespace, status)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_facts_subject ON facts(subject)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_evidence_scope ON evidence_items(tenant_id, user_id, namespace)")

            # Record schema version
            cursor = self._conn.execute("SELECT version FROM schema_migrations WHERE version = ?", (self.SCHEMA_VERSION,))
            if not cursor.fetchone():
                now_iso = datetime.now(timezone.utc).isoformat()
                self._conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                    (self.SCHEMA_VERSION, now_iso, "Initial bi-temporal ledger schema"),
                )
                self._conn.execute(f"PRAGMA user_version = {self.SCHEMA_VERSION}")

    def close(self) -> None:
        """Closes the underlying SQLite connection cleanly."""
        if self._conn:
            self._conn.close()

    def doctor(self) -> Dict[str, Any]:
        """Runs health checks, schema verification, and database diagnostics without exposing secrets."""
        try:
            cursor = self._conn.execute("PRAGMA integrity_check")
            integrity = cursor.fetchone()[0]

            cursor = self._conn.execute("PRAGMA user_version")
            user_ver = cursor.fetchone()[0]

            facts_count = self._conn.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            evidence_count = self._conn.execute("SELECT COUNT(*) FROM evidence_items").fetchone()[0]
            links_count = self._conn.execute("SELECT COUNT(*) FROM evidence_links").fetchone()[0]
            tombstones_count = self._conn.execute("SELECT COUNT(*) FROM audit_tombstones").fetchone()[0]

            return {
                "status": "HEALTHY" if integrity == "ok" else "DEGRADED",
                "backend": "SQLite",
                "db_path": self.db_path,
                "schema_version": user_ver or self.SCHEMA_VERSION,
                "integrity_check": integrity,
                "tables": {
                    "facts": facts_count,
                    "evidence_items": evidence_count,
                    "evidence_links": links_count,
                    "audit_tombstones": tombstones_count,
                },
                "journal_mode": "WAL",
                "foreign_keys": "ON",
            }
        except Exception as e:
            return {
                "status": "ERROR",
                "backend": "SQLite",
                "db_path": self.db_path,
                "error": str(e),
            }

    def _row_to_fact(self, row: sqlite3.Row) -> Fact:
        data = dict(row)
        metadata_dict = json.loads(data["metadata"]) if data.get("metadata") else {}
        if not metadata_dict.get("source_interaction_id"):
            metadata_dict["source_interaction_id"] = "[REDACTED]"

        valid_time = None
        if data.get("valid_from") or data.get("valid_to"):
            valid_time = TemporalInterval(
                valid_from=datetime.fromisoformat(data["valid_from"]) if data.get("valid_from") else None,
                valid_to=datetime.fromisoformat(data["valid_to"]) if data.get("valid_to") else None,
            )

        system_time = TemporalInterval(
            valid_from=datetime.fromisoformat(data["system_from"]) if data.get("system_from") else datetime.now(timezone.utc),
            valid_to=datetime.fromisoformat(data["system_to"]) if data.get("system_to") else None,
        )

        recorded_time = (
            datetime.fromisoformat(data["recorded_at"])
            if data.get("recorded_at")
            else datetime.now(timezone.utc)
        )

        modality = ClaimModality(data.get("modality") or "fact")
        claim_type = ClaimType(data.get("claim_type") or "user_reported")

        return Fact(
            id=data["id"],
            scope=Scope(
                tenant_id=data.get("tenant_id") or "default_tenant",
                user_id=data.get("user_id") or "default_user",
                namespace=data.get("namespace") or "default",
            ),
            subject=data["subject"],
            predicate=data["predicate"],
            object_=data["object"],
            status=FactStatus(data["status"]),
            modality=modality,
            claim_type=claim_type,
            valid_time=valid_time,
            system_time=system_time,
            recorded_time=recorded_time,
            metadata=metadata_dict,
            superseded_by=data.get("superseded_by"),
        )

    def save(self, fact: Fact) -> None:
        valid_from = fact.valid_time.valid_from.isoformat() if fact.valid_time and fact.valid_time.valid_from else None
        valid_to = fact.valid_time.valid_to.isoformat() if fact.valid_time and fact.valid_time.valid_to else None
        system_from = fact.system_time.valid_from.isoformat() if fact.system_time and fact.system_time.valid_from else datetime.now(timezone.utc).isoformat()
        system_to = fact.system_time.valid_to.isoformat() if fact.system_time and fact.system_time.valid_to else None
        recorded_at = fact.recorded_time.isoformat()

        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO facts (
                    id, tenant_id, user_id, namespace,
                    subject, predicate, object, status,
                    modality, claim_type,
                    valid_from, valid_to, system_from, system_to,
                    recorded_at, metadata, superseded_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fact.id,
                    fact.scope.tenant_id,
                    fact.scope.user_id,
                    fact.scope.namespace,
                    fact.subject,
                    fact.predicate,
                    fact.object_,
                    fact.status.value,
                    fact.modality.value,
                    fact.claim_type.value,
                    valid_from,
                    valid_to,
                    system_from,
                    system_to,
                    recorded_at,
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
        valid_from = fact.valid_time.valid_from.isoformat() if fact.valid_time and fact.valid_time.valid_from else None
        valid_to = fact.valid_time.valid_to.isoformat() if fact.valid_time and fact.valid_time.valid_to else None
        system_from = fact.system_time.valid_from.isoformat() if fact.system_time and fact.system_time.valid_from else datetime.now(timezone.utc).isoformat()
        system_to = fact.system_time.valid_to.isoformat() if fact.system_time and fact.system_time.valid_to else None

        with self._conn:
            self._conn.execute(
                """
                UPDATE facts
                SET tenant_id = ?, user_id = ?, namespace = ?,
                    subject = ?, predicate = ?, object = ?, status = ?,
                    modality = ?, claim_type = ?,
                    valid_from = ?, valid_to = ?, system_from = ?, system_to = ?,
                    metadata = ?, superseded_by = ?
                WHERE id = ?
                """,
                (
                    fact.scope.tenant_id,
                    fact.scope.user_id,
                    fact.scope.namespace,
                    fact.subject,
                    fact.predicate,
                    fact.object_,
                    fact.status.value,
                    fact.modality.value,
                    fact.claim_type.value,
                    valid_from,
                    valid_to,
                    system_from,
                    system_to,
                    fact.metadata.model_dump_json(),
                    fact.superseded_by,
                    fact.id,
                ),
            )

    def get_all_by_status(
        self,
        status: FactStatus = FactStatus.ACTIVE,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        if scope:
            cursor = self._conn.execute(
                """
                SELECT * FROM facts
                WHERE status = ? AND tenant_id = ? AND user_id = ? AND namespace = ?
                """,
                (status.value, scope.tenant_id, scope.user_id, scope.namespace),
            )
        else:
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

    def inspect_claim(self, claim_id: str) -> Optional[InspectionResult]:
        """Gathers full claim details, evidence items, and revision lineage."""
        claim = self.get_by_id(claim_id)
        if not claim:
            return None
        evidence = self.get_evidence_for_claim(claim_id)
        history = self.get_history(claim_id)
        return InspectionResult(
            claim=claim,
            evidence=evidence,
            revision_history=history,
        )

    def export_data(self, scope: Scope) -> Dict[str, Any]:
        """Exports all claims and attached evidence for a user in a structured format."""
        cursor = self._conn.execute(
            """
            SELECT * FROM facts
            WHERE tenant_id = ? AND user_id = ? AND namespace = ?
            ORDER BY recorded_at ASC
            """,
            (scope.tenant_id, scope.user_id, scope.namespace),
        )
        claims = [self._row_to_fact(row) for row in cursor.fetchall()]
        serialized_claims = []
        for c in claims:
            evs = self.get_evidence_for_claim(c.id)
            c_dict = c.model_dump(mode="json")
            c_dict["evidence"] = [e.model_dump(mode="json") for e in evs]
            serialized_claims.append(c_dict)

        return {
            "version": "1.0",
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "scope": scope.model_dump(mode="json"),
            "total_claims": len(serialized_claims),
            "claims": serialized_claims,
        }

    def purge_by_subject(self, subject: str, scope: Optional[Scope] = None) -> int:
        import hashlib
        ts_now = datetime.now(timezone.utc).isoformat()

        if scope:
            cursor = self._conn.execute(
                """
                SELECT id, subject, predicate, object FROM facts
                WHERE LOWER(subject) = LOWER(?) AND tenant_id = ? AND user_id = ? AND namespace = ?
                """,
                (subject.strip(), scope.tenant_id, scope.user_id, scope.namespace),
            )
        else:
            cursor = self._conn.execute(
                "SELECT id, subject, predicate, object FROM facts WHERE LOWER(subject) = LOWER(?)",
                (subject.strip(),),
            )
        matching_rows = cursor.fetchall()
        if not matching_rows:
            return 0

        with self._conn:
            for r in matching_rows:
                cid, s, p, o = r["id"], r["subject"], r["predicate"], r["object"]
                audit_hash = hashlib.sha256(f"{s}:{p}:{o}:{cid}".encode("utf-8")).hexdigest()

                self._conn.execute(
                    "INSERT OR REPLACE INTO audit_tombstones (claim_id, purged_at, audit_hash, content_cleared) VALUES (?, ?, ?, 1)",
                    (cid, ts_now, audit_hash),
                )

                ev_cursor = self._conn.execute("SELECT evidence_id FROM evidence_links WHERE claim_id = ?", (cid,))
                ev_ids = [row["evidence_id"] for row in ev_cursor.fetchall()]
                for evid in ev_ids:
                    self._conn.execute("DELETE FROM evidence_items WHERE id = ?", (evid,))
                self._conn.execute("DELETE FROM evidence_links WHERE claim_id = ?", (cid,))

                self._conn.execute(
                    """
                    UPDATE facts
                    SET subject = '[REDACTED]', predicate = '[REDACTED]', object = '[REDACTED]',
                        status = ?, metadata = '{"source_interaction_id": "[REDACTED]"}', system_to = ?
                    WHERE id = ?
                    """,
                    (FactStatus.FORGOTTEN.value, ts_now, cid),
                )

            return len(matching_rows)

    def save_evidence(self, evidence: EvidenceItem) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO evidence_items (
                    id, tenant_id, user_id, namespace, turn_id, content, speaker, timestamp, content_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence.id,
                    evidence.scope.tenant_id,
                    evidence.scope.user_id,
                    evidence.scope.namespace,
                    evidence.turn_id,
                    evidence.content,
                    evidence.speaker,
                    evidence.timestamp.isoformat(),
                    evidence.content_hash,
                ),
            )

    def link_evidence(
        self,
        claim_id: str,
        evidence_id: str,
        link_type: EvidenceLinkType = EvidenceLinkType.SUPPORTS,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO evidence_links (claim_id, evidence_id, link_type)
                VALUES (?, ?, ?)
                """,
                (claim_id, evidence_id, link_type.value),
            )

    def get_evidence_for_claim(self, claim_id: str) -> List[EvidenceItem]:
        cursor = self._conn.execute(
            """
            SELECT e.* FROM evidence_items e
            JOIN evidence_links l ON e.id = l.evidence_id
            WHERE l.claim_id = ?
            """,
            (claim_id,),
        )
        items = []
        for row in cursor.fetchall():
            d = dict(row)
            items.append(
                EvidenceItem(
                    id=d["id"],
                    scope=Scope(
                        tenant_id=d.get("tenant_id") or "default_tenant",
                        user_id=d.get("user_id") or "default_user",
                        namespace=d.get("namespace") or "default",
                    ),
                    turn_id=d["turn_id"],
                    content=d["content"],
                    speaker=d["speaker"],
                    timestamp=datetime.fromisoformat(d["timestamp"]),
                    content_hash=d.get("content_hash"),
                )
            )
        return items

    def get_active_claims_at(
        self,
        target_time: datetime,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        if scope:
            cursor = self._conn.execute(
                """
                SELECT * FROM facts
                WHERE status IN (?, ?) AND tenant_id = ? AND user_id = ? AND namespace = ?
                """,
                (FactStatus.ACTIVE.value, FactStatus.SUPERSEDED.value, scope.tenant_id, scope.user_id, scope.namespace),
            )
        else:
            cursor = self._conn.execute(
                "SELECT * FROM facts WHERE status IN (?, ?)",
                (FactStatus.ACTIVE.value, FactStatus.SUPERSEDED.value),
            )
        candidates = [self._row_to_fact(row) for row in cursor.fetchall()]

        valid_at_time = []
        for fact in candidates:
            if fact.valid_time:
                if fact.valid_time.is_valid_at(target_time):
                    valid_at_time.append(fact)
            else:
                if fact.recorded_time <= target_time:
                    valid_at_time.append(fact)
        return valid_at_time

    def get_claims_known_at(
        self,
        system_time: datetime,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        iso_sys = system_time.isoformat()
        if scope:
            cursor = self._conn.execute(
                """
                SELECT * FROM facts
                WHERE status != ?
                  AND system_from <= ?
                  AND (system_to IS NULL OR system_to > ?)
                  AND tenant_id = ? AND user_id = ? AND namespace = ?
                """,
                (FactStatus.FORGOTTEN.value, iso_sys, iso_sys, scope.tenant_id, scope.user_id, scope.namespace),
            )
        else:
            cursor = self._conn.execute(
                """
                SELECT * FROM facts
                WHERE status != ?
                  AND system_from <= ?
                  AND (system_to IS NULL OR system_to > ?)
                """,
                (FactStatus.FORGOTTEN.value, iso_sys, iso_sys),
            )
        return [self._row_to_fact(row) for row in cursor.fetchall()]
