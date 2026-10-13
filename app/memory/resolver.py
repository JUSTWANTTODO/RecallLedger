from typing import List, Tuple

from app.memory.domain import Fact, FactStatus
from app.memory.ports import MemoryRepository


class FactResolver:
    """
    Resolves contradictions and updates facts in the memory repository.
    When a new fact contradicts an existing active fact, the older fact is superseded.
    """

    def __init__(self, repository: MemoryRepository):
        self.repository = repository

    def resolve_and_store(
        self, new_facts: List[Fact]
    ) -> List[Tuple[Fact, List[str]]]:
        """
        Stores new facts, detecting contradictions with existing ACTIVE facts.
        If a new fact contradicts an existing ACTIVE fact (same subject and predicate,
        different object), it supersedes the existing fact.
        
        Returns:
            A list of tuples: (stored_fact, list_of_superseded_fact_ids)
        """
        results: List[Tuple[Fact, List[str]]] = []
        active_facts = self.repository.get_all_by_status(FactStatus.ACTIVE)

        for new_fact in new_facts:
            superseded_ids: List[str] = []
            for active_fact in list(active_facts):
                if (
                    active_fact.subject.lower() == new_fact.subject.lower()
                    and active_fact.predicate.lower() == new_fact.predicate.lower()
                ):
                    if active_fact.object_.lower() != new_fact.object_.lower():
                        # Contradiction detected: supersede the old fact
                        superseded = active_fact.supersede(new_fact.id)
                        self.repository.update(superseded)
                        superseded_ids.append(active_fact.id)

                        # Remove from local active facts tracker
                        active_facts.remove(active_fact)

            self.repository.save(new_fact)
            active_facts.append(new_fact)
            results.append((new_fact, superseded_ids))

        return results
