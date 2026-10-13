import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from recallledger.domain import EvidenceItem, Fact, FactStatus, QueryMode, Scope
from recallledger.ports import MemoryRepository


class RetrievalStatus(str, Enum):
    SUFFICIENT = "sufficient"
    NEEDS_CLARIFICATION = "needs_clarification"
    ABSTAIN = "abstain"


class RetrievedMemory(BaseModel):
    claim: Fact
    score: float
    evidence_items: List[EvidenceItem] = Field(default_factory=list)


class RetrievalResult(BaseModel):
    status: RetrievalStatus
    memories: List[RetrievedMemory]
    diagnostics: Dict[str, Any] = Field(default_factory=dict)


class MemoryRetriever(ABC):
    @abstractmethod
    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> List[Fact]:
        """Retrieves relevant facts for a given query under a specified query mode."""
        pass

    @abstractmethod
    def retrieve_context(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> RetrievalResult:
        """Retrieves structured evidence-grounded memories with confidence and abstention diagnostics."""
        pass


class SimpleMemoryRetriever(MemoryRetriever):
    """
    Tiered bi-temporal memory retriever:
    - Tier 0: Scope and query-mode temporal filtering (current, as_of_valid_time, as_known_at, history).
    - Tier 1: Content overlap scoring requiring predicate/object semantic match.
    - Abstention: Returns ABSTAIN status if confidence is below threshold or only generic subject matches.
    """

    GENERIC_TOKENS = {"user", "human", "is", "in", "to", "at", "the", "a", "an", "of", "for", "with", "my"}

    def __init__(self, repository: MemoryRepository):
        self.repository = repository

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> List[Fact]:
        result = self.retrieve_context(
            query, top_k=top_k, scope=scope, mode=mode, target_time=target_time
        )
        return [rm.claim for rm in result.memories]

    def _normalize_tokens(self, text: str) -> set[str]:
        raw_tokens = re.findall(r"\b\w+\b", text.lower())
        tokens = set()
        synonyms = {
            "i": "user",
            "me": "user",
            "my": "user",
            "mine": "user",
            "live": "lives",
            "living": "lives",
            "reside": "lives",
            "like": "likes",
            "prefer": "prefers",
        }
        for t in raw_tokens:
            tokens.add(t)
            if t in synonyms:
                tokens.add(synonyms[t])
            if len(t) >= 4:
                tokens.add(t[:4])
        return tokens

    def retrieve_context(
        self,
        query: str,
        top_k: int = 5,
        scope: Optional[Scope] = None,
        mode: QueryMode = QueryMode.CURRENT,
        target_time: Optional[datetime] = None,
    ) -> RetrievalResult:
        t_now = target_time or datetime.now(timezone.utc)

        if mode == QueryMode.AS_OF_VALID_TIME:
            candidate_facts = self.repository.get_active_claims_at(t_now, scope=scope)
        elif mode == QueryMode.AS_KNOWN_AT:
            candidate_facts = self.repository.get_claims_known_at(t_now, scope=scope)
        elif mode == QueryMode.HISTORY:
            active = self.repository.get_all_by_status(FactStatus.ACTIVE, scope=scope)
            superseded = self.repository.get_all_by_status(FactStatus.SUPERSEDED, scope=scope)
            disputed = self.repository.get_all_by_status(FactStatus.DISPUTED, scope=scope)
            retracted = self.repository.get_all_by_status(FactStatus.RETRACTED, scope=scope)
            candidate_facts = active + superseded + disputed + retracted
        else:
            active_facts = self.repository.get_all_by_status(FactStatus.ACTIVE, scope=scope)
            candidate_facts = []
            for f in active_facts:
                if f.valid_time:
                    if f.valid_time.is_valid_at(t_now):
                        candidate_facts.append(f)
                else:
                    candidate_facts.append(f)

        query_tokens = self._normalize_tokens(query)

        scored_memories: List[RetrievedMemory] = []
        for fact in candidate_facts:
            if fact.status == FactStatus.FORGOTTEN or fact.subject == "[REDACTED]":
                continue

            fact_text = f"{fact.subject} {fact.predicate} {fact.object_}"
            fact_tokens = self._normalize_tokens(fact_text)

            intersection = query_tokens.intersection(fact_tokens)
            # Require at least one non-generic informative token to match
            substantive_tokens = intersection - self.GENERIC_TOKENS
            if substantive_tokens:
                score = len(intersection) / max(1, len(fact_tokens))
                evidence = self.repository.get_evidence_for_claim(fact.id)
                scored_memories.append(
                    RetrievedMemory(
                        claim=fact,
                        score=round(score, 3),
                        evidence_items=evidence,
                    )
                )

        scored_memories.sort(key=lambda x: x.score, reverse=True)
        top_memories = scored_memories[:top_k]

        if not top_memories:
            status = RetrievalStatus.ABSTAIN
        elif top_memories[0].score < 0.15:
            status = RetrievalStatus.NEEDS_CLARIFICATION
        else:
            status = RetrievalStatus.SUFFICIENT

        return RetrievalResult(
            status=status,
            memories=top_memories,
            diagnostics={
                "evaluated_candidates": len(candidate_facts),
                "matched_count": len(top_memories),
                "query_mode": mode.value,
                "scope": scope.to_key() if scope else "global",
            },
        )
