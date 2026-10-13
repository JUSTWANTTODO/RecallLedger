from abc import ABC, abstractmethod
from typing import List

from app.memory.domain import Fact, FactStatus
from app.memory.ports import MemoryRepository


class MemoryRetriever(ABC):
    @abstractmethod
    def retrieve(self, query: str, top_k: int = 5) -> List[Fact]:
        """Retrieves active, relevant facts for a given query."""
        pass


class SimpleMemoryRetriever(MemoryRetriever):
    """
    Retrieves only ACTIVE facts, scoring relevance based on token overlap with the query.
    Ensures stale (superseded or forgotten) facts are never returned to prevent
    context contamination.
    """

    def __init__(self, repository: MemoryRepository):
        self.repository = repository

    def retrieve(self, query: str, top_k: int = 5) -> List[Fact]:
        active_facts = self.repository.get_all_by_status(FactStatus.ACTIVE)
        query_words = set(query.lower().split())

        scored_facts = []
        for fact in active_facts:
            # Construct a searchable string representation of the fact
            fact_text = f"{fact.subject} {fact.predicate} {fact.object_}".lower()
            fact_words = set(fact_text.split())

            # Word overlap score
            overlap = len(query_words.intersection(fact_words))
            if overlap > 0:
                scored_facts.append((overlap, fact))

        # Sort descending by relevance score
        scored_facts.sort(key=lambda x: x[0], reverse=True)
        return [fact for _, fact in scored_facts[:top_k]]
