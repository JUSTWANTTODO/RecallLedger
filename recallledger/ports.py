from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional

from recallledger.domain import (
    Fact,
    FactStatus,
    Scope,
    EvidenceItem,
    EvidenceLinkType,
)


class MemoryRepository(ABC):
    @abstractmethod
    def save(self, fact: Fact) -> None:
        """Saves a new fact to the repository."""
        pass

    @abstractmethod
    def get_by_id(self, fact_id: str) -> Optional[Fact]:
        """Retrieves a fact by its ID."""
        pass

    @abstractmethod
    def update(self, fact: Fact) -> None:
        """Updates an existing fact."""
        pass

    @abstractmethod
    def get_all_by_status(
        self,
        status: FactStatus = FactStatus.ACTIVE,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        """Retrieves all facts with a given status, optionally filtered by scope."""
        pass

    @abstractmethod
    def get_history(self, fact_id: str) -> List[Fact]:
        """Retrieves the history chain of a fact (from original to current)."""
        pass

    @abstractmethod
    def purge_by_subject(self, subject: str, scope: Optional[Scope] = None) -> int:
        """Purges facts matching subject for privacy/GDPR compliance."""
        pass

    @abstractmethod
    def save_evidence(self, evidence: EvidenceItem) -> None:
        """Persists a raw evidence item."""
        pass

    @abstractmethod
    def link_evidence(
        self,
        claim_id: str,
        evidence_id: str,
        link_type: EvidenceLinkType = EvidenceLinkType.SUPPORTS,
    ) -> None:
        """Associates an evidence item with a claim."""
        pass

    @abstractmethod
    def get_evidence_for_claim(self, claim_id: str) -> List[EvidenceItem]:
        """Retrieves all evidence items linked to a given claim."""
        pass

    @abstractmethod
    def get_active_claims_at(
        self,
        target_time: datetime,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        """Retrieves facts that were actively valid at a specific real-world point in time."""
        pass

    @abstractmethod
    def get_claims_known_at(
        self,
        system_time: datetime,
        scope: Optional[Scope] = None,
    ) -> List[Fact]:
        """Reconstructs what the system recorded/believed at a specified system transaction time."""
        pass

    @abstractmethod
    def doctor(self) -> Dict[str, Any]:
        """Performs storage connectivity, schema, and integrity diagnostics."""
        pass

    @abstractmethod
    def close(self) -> None:
        """Closes any underlying database connections cleanly."""
        pass


class FactExtractor(ABC):
    @abstractmethod
    def extract_facts(
        self, text: str, interaction_id: str = "manual", speaker: str = "user"
    ) -> List[Fact]:
        pass


class FactResolverPort(ABC):
    @abstractmethod
    def resolve_and_store(self, new_facts: List[Fact]) -> List[tuple]:
        pass


class MemoryRetrieverPort(ABC):
    @abstractmethod
    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: Any = None,
        target_time: Optional[datetime] = None,
    ) -> List[Fact]:
        pass
