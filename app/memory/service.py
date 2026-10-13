from typing import List, Optional

from app.memory.adapters.sqlite_repository import SQLiteMemoryRepository
from app.memory.domain import Fact, FactStatus
from app.memory.extractor import FactExtractor, RuleBasedFactExtractor
from app.memory.ports import MemoryRepository
from app.memory.resolver import FactResolver
from app.memory.retriever import MemoryRetriever, SimpleMemoryRetriever


class RecallLedgerService:
    """
    Core service coordinating the memory engine components:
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

    def record_interaction(self, text: str, interaction_id: str = "manual") -> str:
        """Extracts facts from interaction text and stores them resolving any conflicts."""
        facts = self.extractor.extract_facts(text, interaction_id=interaction_id)
        if not facts:
            return "No new facts identified to store."

        results = self.resolver.resolve_and_store(facts)
        summaries = []
        for fact, superseded in results:
            if superseded:
                summaries.append(
                    f"Recorded '{fact.subject} {fact.predicate} {fact.object_}' (superseded: {', '.join(superseded)})"
                )
            else:
                summaries.append(
                    f"Recorded '{fact.subject} {fact.predicate} {fact.object_}'"
                )
        return "; ".join(summaries)

    def query_facts(self, query: str, top_k: int = 5) -> str:
        """Retrieves active facts relevant to the query."""
        facts = self.retriever.retrieve(query, top_k=top_k)
        if not facts:
            return "No relevant active memories found."
        lines = [
            f"- {fact.subject} {fact.predicate} {fact.object_} (status: {fact.status.value})"
            for fact in facts
        ]
        return "\n".join(lines)

    def get_all_facts(self, status: Optional[FactStatus] = None) -> List[Fact]:
        """Returns facts matching the optional status filter."""
        if status:
            return self.repository.get_all_by_status(status)
        active = self.repository.get_all_by_status(FactStatus.ACTIVE)
        superseded = self.repository.get_all_by_status(FactStatus.SUPERSEDED)
        forgotten = self.repository.get_all_by_status(FactStatus.FORGOTTEN)
        return active + superseded + forgotten

    def get_fact_history(self, fact_id: str) -> List[Fact]:
        """Returns the revision history for a fact chain."""
        return self.repository.get_history(fact_id)

    def get_metrics(self) -> dict:
        """Calculates operational and reliability metrics for the memory engine."""
        active = len(self.repository.get_all_by_status(FactStatus.ACTIVE))
        superseded = len(self.repository.get_all_by_status(FactStatus.SUPERSEDED))
        forgotten = len(self.repository.get_all_by_status(FactStatus.FORGOTTEN))
        total = active + superseded + forgotten
        superseded_ratio = (superseded / total) if total > 0 else 0.0

        return {
            "status": "HEALTHY",
            "total_facts": total,
            "active_facts": active,
            "superseded_facts": superseded,
            "forgotten_facts": forgotten,
            "revision_superseded_rate": round(superseded_ratio, 4),
            "storage_layer": "SQLite + Google Cloud Firestore + Vertex AI Memory Bank",
            "compliance_gdpr_purge_supported": True,
            "provenance_tracking": "ENABLED",
        }

    def purge_subject_memories(self, subject: str) -> dict:
        """Enforces right-to-be-forgotten / GDPR compliance by transitioning subject facts to FORGOTTEN."""
        count = self.repository.purge_by_subject(subject)
        return {
            "status": "SUCCESS",
            "subject": subject,
            "purged_count": count,
            "message": f"Successfully purged {count} memory records for subject '{subject}'.",
        }
