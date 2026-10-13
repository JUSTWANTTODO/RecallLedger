import re
import uuid
from abc import ABC, abstractmethod
from typing import List

from app.memory.domain import Fact, FactMetadata, FactStatus


class FactExtractor(ABC):
    @abstractmethod
    def extract_facts(self, text: str, interaction_id: str) -> List[Fact]:
        """Extracts facts from a conversation turn."""
        pass


class RuleBasedFactExtractor(FactExtractor):
    """
    Heuristic/rule-based fact extractor for extracting simple subject-predicate-object
    relations from common conversational statements.
    """

    PATTERNS = [
        # "I live in <city>" -> (User, lives in, <city>)
        (r"\b(?:I|i) live in ([a-zA-Z\s]+?)(?:\.|$)", "User", "lives in"),
        # "I moved to <city>" -> (User, lives in, <city>)
        (r"\b(?:I|i) moved to ([a-zA-Z\s]+?)(?:\.|$)", "User", "lives in"),
        # "My favorite <item> is <value>" -> (User, favorite <item>, <value>)
        (r"\b(?:M|m)y favorite ([a-zA-Z]+) is ([a-zA-Z\s]+?)(?:\.|$)", "User", "favorite {}"),
        # "I like <item>" -> (User, likes, <item>)
        (r"\b(?:I|i) like ([a-zA-Z\s]+?)(?:\.|$)", "User", "likes"),
        # "I prefer <item>" -> (User, prefers, <item>)
        (r"\b(?:I|i) prefer ([a-zA-Z\s]+?)(?:\.|$)", "User", "prefers"),
        # "My name is <name>" -> (User, name is, <name>)
        (r"\b(?:M|m)y name is ([a-zA-Z\s]+?)(?:\.|$)", "User", "name is"),
    ]

    def extract_facts(self, text: str, interaction_id: str) -> List[Fact]:
        facts: List[Fact] = []
        for pattern_info in self.PATTERNS:
            pattern = pattern_info[0]
            matches = re.finditer(pattern, text)
            for m in matches:
                groups = m.groups()
                if len(groups) == 1:
                    subject = pattern_info[1]
                    predicate = pattern_info[2]
                    obj = groups[0].strip()
                elif len(groups) == 2:
                    subject = pattern_info[1]
                    predicate = pattern_info[2].format(groups[0].strip())
                    obj = groups[1].strip()
                else:
                    continue

                fact = Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate=predicate,
                    object_=obj,
                    status=FactStatus.ACTIVE,
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.95,
                    ),
                )
                facts.append(fact)
        return facts
