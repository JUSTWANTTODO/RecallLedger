from abc import ABC, abstractmethod
from typing import List, Optional

from app.memory.domain import Fact, FactStatus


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
    def get_all_by_status(self, status: FactStatus = FactStatus.ACTIVE) -> List[Fact]:
        """Retrieves all facts with a given status."""
        pass

    @abstractmethod
    def get_history(self, fact_id: str) -> List[Fact]:
        """Retrieves the history chain of a fact (from original to current)."""
        pass

    @abstractmethod
    def purge_by_subject(self, subject: str) -> int:
        """Purges facts matching subject for privacy/GDPR compliance."""
        pass
