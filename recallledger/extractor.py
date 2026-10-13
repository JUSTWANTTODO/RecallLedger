import re
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import List, Optional

from recallledger.domain import (
    ClaimModality,
    ClaimType,
    Fact,
    FactMetadata,
    FactStatus,
    TemporalInterval,
)
from recallledger.ports import FactExtractor


class RuleBasedFactExtractor(FactExtractor):
    """
    Deterministic rule-based fact extractor for subject-predicate-object relations
    with speaker attribution, assertion modality, and temporal validity intervals.
    Operates without external LLM dependencies.
    """

    def extract_facts(
        self,
        text: str,
        interaction_id: str,
        speaker: str = "user",
    ) -> List[Fact]:
        facts: List[Fact] = []
        is_user = speaker.lower() in ("user", "human", "customer")
        subject = "User" if is_user else speaker.capitalize()
        claim_type = ClaimType.USER_REPORTED if is_user else ClaimType.INFERRED

        # 1. Temporal residence pattern: "I lived in <city> in <year>"
        m_hist = re.search(r"\b(?:I|i) lived in ([a-zA-Z\s]+?) in (\d{4})\b", text)
        if m_hist:
            city, year = m_hist.group(1).strip(), int(m_hist.group(2))
            valid_from = datetime(year, 1, 1, tzinfo=timezone.utc)
            valid_to = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
            facts.append(
                Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate="lives in",
                    object_=city,
                    status=FactStatus.ACTIVE,
                    modality=ClaimModality.FACT,
                    claim_type=claim_type,
                    valid_time=TemporalInterval(valid_from=valid_from, valid_to=valid_to),
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.95,
                    ),
                )
            )

        # 2. Plan / Hypothetical: "I might move to <city>"
        m_plan = re.search(r"\b(?:I|i) might move to ([a-zA-Z\s]+?)(?:\.|$)", text)
        if m_plan:
            city = m_plan.group(1).strip()
            facts.append(
                Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate="plans to move to",
                    object_=city,
                    status=FactStatus.ACTIVE,
                    modality=ClaimModality.PLAN,
                    claim_type=claim_type,
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.85,
                    ),
                )
            )

        # 3. Explicit correction: "I used <item1> before; now I prefer <item2>"
        m_used_now = re.search(r"\b(?:I|i) used ([a-zA-Z\s]+?) before; now (?:I|i) prefer ([a-zA-Z\s]+?)(?:\.|$)", text)
        if m_used_now:
            item1, item2 = m_used_now.group(1).strip(), m_used_now.group(2).strip()
            # Historical preference
            facts.append(
                Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate="prefers",
                    object_=item1,
                    status=FactStatus.SUPERSEDED,
                    modality=ClaimModality.PREFERENCE,
                    claim_type=claim_type,
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.95,
                    ),
                )
            )
            # Current preference
            facts.append(
                Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate="prefers",
                    object_=item2,
                    status=FactStatus.ACTIVE,
                    modality=ClaimModality.PREFERENCE,
                    claim_type=claim_type,
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.95,
                    ),
                )
            )
            return facts

        # 4. Negative preference: "I don't like <item>" / "I do not like <item>"
        m_neg = re.search(r"\b(?:I|i) (?:do not|don't) like ([a-zA-Z\s]+?)(?:\.|$)", text)
        if m_neg:
            item = m_neg.group(1).strip()
            facts.append(
                Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate="dislikes",
                    object_=item,
                    status=FactStatus.ACTIVE,
                    modality=ClaimModality.PREFERENCE,
                    claim_type=claim_type,
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.95,
                    ),
                )
            )

        # 5. Additive like: "I also like <item>"
        m_also = re.search(r"\b(?:I|i) also like ([a-zA-Z\s]+?)(?:\.|$)", text)
        if m_also:
            item = m_also.group(1).strip()
            facts.append(
                Fact(
                    id=str(uuid.uuid4()),
                    subject=subject,
                    predicate="likes",
                    object_=item,
                    status=FactStatus.ACTIVE,
                    modality=ClaimModality.PREFERENCE,
                    claim_type=claim_type,
                    metadata=FactMetadata(
                        source_interaction_id=interaction_id,
                        extraction_confidence=0.95,
                    ),
                )
            )

        # Standard base patterns
        base_patterns = [
            (r"\b(?:I|i) live in ([a-zA-Z\s]+?)(?:\s+in\s+\d{4})?(?:\.|$)", subject, "lives in", ClaimModality.FACT),
            (r"\b(?:I|i) moved to ([a-zA-Z\s]+?)(?:\.|$)", subject, "lives in", ClaimModality.FACT),
            (r"\b(?:M|m)y favorite ([a-zA-Z]+) is ([a-zA-Z\s]+?)(?:\.|$)", subject, "favorite {}", ClaimModality.PREFERENCE),
            (r"\b(?:I|i) like ([a-zA-Z\s]+?)(?:\.|$)", subject, "likes", ClaimModality.PREFERENCE),
            (r"\b(?:I|i) prefer ([a-zA-Z\s]+?)(?:\.|$)", subject, "prefers", ClaimModality.PREFERENCE),
            (r"\b(?:M|m)y name is ([a-zA-Z\s]+?)(?:\.|$)", subject, "name is", ClaimModality.FACT),
        ]

        if not facts:
            for pattern_info in base_patterns:
                pattern = pattern_info[0]
                matches = re.finditer(pattern, text)
                for m in matches:
                    groups = m.groups()
                    if len(groups) == 1:
                        subj = pattern_info[1]
                        predicate = pattern_info[2]
                        obj = groups[0].strip()
                    elif len(groups) == 2:
                        subj = pattern_info[1]
                        predicate = pattern_info[2].format(groups[0].strip())
                        obj = groups[1].strip()
                    else:
                        continue

                    valid_time = None
                    m_year = re.search(r"\bin (\d{4})\b", text)
                    if m_year:
                        yr = int(m_year.group(1))
                        valid_time = TemporalInterval(
                            valid_from=datetime(yr, 1, 1, tzinfo=timezone.utc),
                            valid_to=datetime(yr, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
                        )

                    fact = Fact(
                        id=str(uuid.uuid4()),
                        subject=subj,
                        predicate=predicate,
                        object_=obj,
                        status=FactStatus.ACTIVE,
                        modality=pattern_info[3],
                        claim_type=claim_type,
                        valid_time=valid_time,
                        metadata=FactMetadata(
                            source_interaction_id=interaction_id,
                            extraction_confidence=0.95,
                        ),
                    )
                    facts.append(fact)
                    break

        return facts
