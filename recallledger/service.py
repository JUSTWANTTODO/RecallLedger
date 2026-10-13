import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from recallledger.domain import (
    ClaimModality,
    ClaimStatus,
    ClaimType,
    EvidenceItem,
    EvidenceLinkType,
    Fact,
    FactMetadata,
    FactStatus,
    InspectionResult,
    QueryMode,
    Scope,
    TemporalInterval,
)
from recallledger.extractor import RuleBasedFactExtractor
from recallledger.operations import MemoryOperation, OperationResult, OperationType
from recallledger.ports import FactExtractor, MemoryRepository
from recallledger.repository import SQLiteMemoryRepository
from recallledger.resolver import FactResolver
from recallledger.retriever import MemoryRetriever, RetrievalResult, SimpleMemoryRetriever


class RecallLedgerService:
    """
    Core framework-neutral service coordinating the memory engine components:
    Repository, Extractor, Resolver, and Retriever.
    """

    def __init__(
        self,
        repository: Optional[MemoryRepository] = None,
        extractor: Optional[FactExtractor] = None,
        retriever: Optional[MemoryRetriever] = None,
    ):
        self.repository = repository or SQLiteMemoryRepository()
        self.extractor = extractor or RuleBasedFactExtractor()
        self.resolver = FactResolver(self.repository)
        self.retriever = retriever or SimpleMemoryRetriever(self.repository)

    def record_interaction(
        self,
        text: str,
        interaction_id: str = "manual",
        scope: Optional[Scope] = None,
        speaker: str = "user",
        valid_time: Optional[TemporalInterval] = None,
    ) -> str:
        """Extracts facts from interaction text and stores them, resolving any conflicts."""
        active_scope = scope or Scope()
        facts = self.extractor.extract_facts(text, interaction_id=interaction_id, speaker=speaker)
        if not facts:
            return "No new facts identified to store."

        evidence = EvidenceItem(
            turn_id=interaction_id,
            scope=active_scope,
            content=text,
            speaker=speaker,
            timestamp=datetime.now(timezone.utc),
        )
        self.repository.save_evidence(evidence)

        for f in facts:
            f.scope = active_scope
            if valid_time:
                f.valid_time = valid_time
            f.metadata.evidence_ids.append(evidence.id)

        results = self.resolver.resolve_and_store(facts)

        summaries = []
        for fact, superseded in results:
            self.repository.link_evidence(fact.id, evidence.id, EvidenceLinkType.SUPPORTS)
            if superseded:
                summaries.append(
                    f"Recorded '{fact.subject} {fact.predicate} {fact.object_}' (superseded: {', '.join(superseded)})"
                )
            else:
                summaries.append(
                    f"Recorded '{fact.subject} {fact.predicate} {fact.object_}'"
                )
        return "; ".join(summaries)

    def record_explicit_fact(
        self,
        subject: str,
        predicate: str,
        object_: str,
        scope: Optional[Scope] = None,
        modality: ClaimModality = ClaimModality.FACT,
        claim_type: ClaimType = ClaimType.USER_REPORTED,
        valid_time: Optional[TemporalInterval] = None,
        speaker: str = "user",
        interaction_id: str = "explicit",
    ) -> Fact:
        """Directly stores an explicit fact without requiring natural language extraction."""
        active_scope = scope or Scope()
        evidence_content = f"{subject} {predicate} {object_}"
        evidence = EvidenceItem(
            turn_id=interaction_id,
            scope=active_scope,
            content=evidence_content,
            speaker=speaker,
            timestamp=datetime.now(timezone.utc),
        )
        self.repository.save_evidence(evidence)

        fact = Fact(
            id=str(uuid.uuid4()),
            scope=active_scope,
            subject=subject,
            predicate=predicate,
            object_=object_,
            status=FactStatus.ACTIVE,
            modality=modality,
            claim_type=claim_type,
            valid_time=valid_time,
            metadata=FactMetadata(
                source_interaction_id=interaction_id,
                evidence_ids=[evidence.id],
            ),
        )
        results = self.resolver.resolve_and_store([fact])
        stored_fact, _ = results[0]
        self.repository.link_evidence(stored_fact.id, evidence.id, EvidenceLinkType.SUPPORTS)
        return stored_fact

    def query_facts(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> str:
        """Retrieves active facts relevant to the query under the specified mode as a formatted string."""
        facts = self.retriever.retrieve(
            query, top_k=top_k, scope=scope, mode=mode, target_time=target_time
        )
        if not facts:
            return "No relevant active memories found."
        lines = [
            f"- {fact.subject} {fact.predicate} {fact.object_} (status: {fact.status.value})"
            for fact in facts
        ]
        return "\n".join(lines)

    def retrieve_context(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> RetrievalResult:
        """Retrieves structured evidence-grounded memories with status and diagnostics."""
        return self.retriever.retrieve_context(
            query, top_k=top_k, scope=scope, mode=mode, target_time=target_time
        )

    def execute_operation(self, op: MemoryOperation) -> OperationResult:
        """Executes an explicit memory operation."""
        return self.resolver.execute_operation(op)

    def get_all_facts(
        self,
        status: Optional[FactStatus] = None,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        """Returns facts matching the optional status and scope filters."""
        if status:
            return self.repository.get_all_by_status(status, scope=scope)
        active = self.repository.get_all_by_status(FactStatus.ACTIVE, scope=scope)
        superseded = self.repository.get_all_by_status(FactStatus.SUPERSEDED, scope=scope)
        forgotten = self.repository.get_all_by_status(FactStatus.FORGOTTEN, scope=scope)
        return active + superseded + forgotten

    def get_fact_history(self, fact_id: str) -> List[Fact]:
        """Returns the revision history for a fact chain."""
        return self.repository.get_history(fact_id)

    def inspect_claim(self, claim_id: str) -> Optional[InspectionResult]:
        """Returns a comprehensive inspection packet for a claim."""
        if hasattr(self.repository, "inspect_claim"):
            return self.repository.inspect_claim(claim_id)
        claim = self.repository.get_by_id(claim_id)
        if not claim:
            return None
        ev = self.repository.get_evidence_for_claim(claim_id)
        hist = self.repository.get_history(claim_id)
        return InspectionResult(claim=claim, evidence=ev, revision_history=hist)

    def export_data(self, scope: Optional[Scope] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Exports user records in a documented portable JSON format."""
        active_scope = scope or Scope(user_id=user_id or "default_user")
        if hasattr(self.repository, "export_data"):
            return self.repository.export_data(active_scope)
        claims = self.get_all_facts(scope=active_scope)
        return {
            "version": "1.0",
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "scope": active_scope.model_dump(mode="json"),
            "total_claims": len(claims),
            "claims": [c.model_dump(mode="json") for c in claims],
        }

    def purge_subject_memories(
        self, subject: str, scope: Optional[Scope] = None
    ) -> dict:
        """
        Enforces right-to-be-forgotten / GDPR compliance by permanently redacting personal content,
        deleting linked raw evidence, and retaining non-PII audit tombstones.
        """
        count = self.repository.purge_by_subject(subject, scope=scope)
        return {
            "status": "SUCCESS",
            "subject": subject,
            "scope": scope.to_key() if scope else "global",
            "purged_count": count,
            "receipt": {
                "sqlite_canonical_rows_redacted": count,
                "evidence_spans_deleted": True,
                "audit_tombstones_created": count,
                "projections_status": "COORDINATED_LOCAL",
            },
            "message": f"Successfully purged {count} memory records for subject '{subject}'. Personal data cleared; non-PII audit tombstones preserved.",
        }

    def purge_user_memory(
        self, subject: str = "User", scope: Optional[Scope] = None
    ) -> dict:
        """Alias for purge_subject_memories for convenience."""
        return self.purge_subject_memories(subject=subject, scope=scope)

    def doctor(self) -> Dict[str, Any]:
        """Runs health checks, schema verification, and database diagnostics."""
        if hasattr(self.repository, "doctor"):
            return self.repository.doctor()
        return {"status": "HEALTHY", "backend": "Unknown"}

    def close(self) -> None:
        """Closes the underlying repository cleanly."""
        if hasattr(self.repository, "close"):
            self.repository.close()

    def get_metrics(self, scope: Optional[Scope] = None) -> dict:
        """Calculates operational and reliability metrics for the memory engine."""
        active = len(self.repository.get_all_by_status(FactStatus.ACTIVE, scope=scope))
        superseded = len(self.repository.get_all_by_status(FactStatus.SUPERSEDED, scope=scope))
        forgotten = len(self.repository.get_all_by_status(FactStatus.FORGOTTEN, scope=scope))
        total = active + superseded + forgotten
        superseded_ratio = (superseded / total) if total > 0 else 0.0

        return {
            "status": "HEALTHY",
            "scope": scope.to_key() if scope else "global",
            "total_facts": total,
            "active_facts": active,
            "superseded_facts": superseded,
            "forgotten_facts": forgotten,
            "revision_superseded_rate": round(superseded_ratio, 4),
            "storage_layer": "SQLite (Canonical Ledger) + Optional Projections",
            "compliance_gdpr_purge_supported": True,
            "provenance_tracking": "ENABLED",
        }
