from datetime import datetime
from typing import Any, Dict, List, Optional

from recallledger.domain import (
    ClaimModality,
    ClaimStatus,
    ClaimType,
    Fact,
    FactStatus,
    InspectionResult,
    QueryMode,
    Scope,
    TemporalInterval,
)
from recallledger.operations import MemoryOperation, OperationResult, OperationType
from recallledger.repository import SQLiteMemoryRepository
from recallledger.retriever import RetrievalResult
from recallledger.service import RecallLedgerService


class RecallLedger:
    """
    Primary developer-facing client for RecallLedger.
    Framework-neutral, deterministic long-term memory engine with provenance,
    bi-temporal indexing, and verifiable compliance controls.
    """

    def __init__(self, db_path: str = "./recallledger.db"):
        self.db_path = db_path
        self.repository = SQLiteMemoryRepository(db_path=db_path)
        self.service = RecallLedgerService(repository=self.repository)

    def __enter__(self) -> "RecallLedger":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        """Closes the underlying SQLite connection cleanly."""
        self.repository.close()

    def _resolve_scope(
        self,
        scope: Optional[Scope] = None,
        user_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        namespace: Optional[str] = None,
    ) -> Scope:
        if scope is not None:
            return scope
        return Scope(
            tenant_id=tenant_id or "default_tenant",
            user_id=user_id or "default_user",
            namespace=namespace or "default",
        )

    def add(
        self,
        text: Optional[str] = None,
        subject: Optional[str] = None,
        predicate: Optional[str] = None,
        object_: Optional[str] = None,
        user_id: str = "default_user",
        tenant_id: str = "default_tenant",
        namespace: str = "default",
        scope: Optional[Scope] = None,
        modality: ClaimModality = ClaimModality.FACT,
        claim_type: ClaimType = ClaimType.USER_REPORTED,
        valid_from: Optional[datetime] = None,
        valid_to: Optional[datetime] = None,
        speaker: str = "user",
        interaction_id: str = "turn",
    ) -> str:
        """
        Adds a memory claim to RecallLedger deterministically.
        Accepts either natural language turn 'text' or explicit subject-predicate-object parts.
        """
        active_scope = self._resolve_scope(scope, user_id=user_id, tenant_id=tenant_id, namespace=namespace)
        valid_time = None
        if valid_from or valid_to:
            valid_time = TemporalInterval(valid_from=valid_from, valid_to=valid_to)

        if text is not None:
            return self.service.record_interaction(
                text=text,
                interaction_id=interaction_id,
                scope=active_scope,
                speaker=speaker,
                valid_time=valid_time,
            )
        elif subject and predicate and object_:
            fact = self.service.record_explicit_fact(
                subject=subject,
                predicate=predicate,
                object_=object_,
                scope=active_scope,
                modality=modality,
                claim_type=claim_type,
                valid_time=valid_time,
                speaker=speaker,
                interaction_id=interaction_id,
            )
            return f"Recorded '{fact.subject} {fact.predicate} {fact.object_}' [id: {fact.id}]"
        else:
            raise ValueError("Must provide either 'text' or ('subject', 'predicate', 'object_').")

    def ingest(
        self,
        statement: str,
        interaction_id: str = "client_turn",
        scope: Optional[Scope] = None,
        user_id: Optional[str] = None,
        speaker: str = "user",
        valid_time: Optional[TemporalInterval] = None,
    ) -> str:
        """Records an interaction, extracting facts, establishing provenance, and resolving contradictions."""
        active_scope = self._resolve_scope(scope, user_id=user_id)
        return self.service.record_interaction(
            statement,
            interaction_id=interaction_id,
            scope=active_scope,
            speaker=speaker,
            valid_time=valid_time,
        )

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        user_id: Optional[str] = None,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> List[Fact]:
        """Retrieves active, valid memories matching the query under the specified mode."""
        active_scope = self._resolve_scope(scope, user_id=user_id)
        res = self.service.retrieve_context(
            query, top_k=top_k, scope=active_scope, mode=mode, target_time=target_time
        )
        return [m.claim for m in res.memories]

    def retrieve_context(
        self,
        query: str,
        top_k: int = 5,
        user_id: Optional[str] = None,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> RetrievalResult:
        """Retrieves memories with attached evidence items, score, and abstention status."""
        active_scope = self._resolve_scope(scope, user_id=user_id)
        return self.service.retrieve_context(
            query, top_k=top_k, scope=active_scope, mode=mode, target_time=target_time
        )

    def inspect(self, claim_id: str) -> Optional[InspectionResult]:
        """Inspects a claim and returns its status, timestamps, evidence items, and revision chain."""
        return self.service.inspect_claim(claim_id)

    def history(self, claim_id: str) -> List[Fact]:
        """Retrieves the full revision lineage of a claim."""
        return self.service.get_fact_history(claim_id)

    def export(
        self,
        user_id: Optional[str] = None,
        scope: Optional[Scope] = None,
    ) -> Dict[str, Any]:
        """Exports user records in a documented portable format."""
        active_scope = self._resolve_scope(scope, user_id=user_id)
        return self.service.export_data(scope=active_scope)

    def purge(
        self,
        user_id: Optional[str] = None,
        subject: Optional[str] = None,
        scope: Optional[Scope] = None,
    ) -> Dict[str, Any]:
        """Executes a right-to-be-forgotten / GDPR compliance purge for a user/subject."""
        active_scope = self._resolve_scope(scope, user_id=user_id)
        target_subject = subject or "User"
        return self.service.purge_subject_memories(target_subject, scope=active_scope)

    def doctor(self) -> Dict[str, Any]:
        """Performs storage connectivity, schema, and integrity diagnostics."""
        return self.service.doctor()

    def retract(self, claim_id: str) -> OperationResult:
        """Retracts a claim upon user denial."""
        op = MemoryOperation(
            op_type=OperationType.RETRACT,
            existing_claim_id=claim_id,
            reason="User retracted assertion",
        )
        return self.service.execute_operation(op)

    def dispute(self, claim_id: str, reason: str = "") -> OperationResult:
        """Marks a claim as disputed due to unresolvable conflicting statements."""
        op = MemoryOperation(
            op_type=OperationType.DISPUTE,
            existing_claim_id=claim_id,
            reason=reason,
        )
        return self.service.execute_operation(op)

    def get_history(self, claim_id: str) -> List[Fact]:
        """Backward-compatible alias for history."""
        return self.history(claim_id)

    def health(self, scope: Optional[Scope] = None) -> Dict[str, Any]:
        """Returns health status, active counts, and revision metrics."""
        return self.service.get_metrics(scope=scope)


# Backward-compatible alias
RecallLedgerClient = RecallLedger
