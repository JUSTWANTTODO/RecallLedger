import hashlib
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Scope(BaseModel):
    """Multi-tenant and user isolation namespace."""
    tenant_id: str = "default_tenant"
    user_id: str = "default_user"
    namespace: str = "default"

    def to_key(self) -> str:
        return f"{self.tenant_id}:{self.user_id}:{self.namespace}"


class ClaimStatus(str, Enum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    DISPUTED = "disputed"
    RETRACTED = "retracted"
    EXPIRED = "expired"
    FORGOTTEN = "forgotten"


# Backward-compatible alias
FactStatus = ClaimStatus


class ClaimModality(str, Enum):
    FACT = "fact"
    PREFERENCE = "preference"
    PLAN = "plan"
    HYPOTHETICAL = "hypothetical"
    QUOTATION = "quotation"


class ClaimType(str, Enum):
    USER_REPORTED = "user_reported"
    EXTERNALLY_VERIFIED = "externally_verified"
    INFERRED = "inferred"
    OBSERVATION = "observation"
    DISPUTED = "disputed"


class PropertyCardinality(str, Enum):
    SINGLE_VALUED = "single_valued"
    MULTI_VALUED = "multi_valued"


class QueryMode(str, Enum):
    CURRENT = "current"
    AS_OF_VALID_TIME = "as_of_valid_time"
    AS_KNOWN_AT = "as_known_at"
    HISTORY = "history"


class TemporalInterval(BaseModel):
    """Bi-temporal interval representing valid-world time or system transaction time."""
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None

    def is_valid_at(self, target: datetime) -> bool:
        if self.valid_from and target < self.valid_from:
            return False
        if self.valid_to and target > self.valid_to:
            return False
        return True


class EvidenceLinkType(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    QUALIFIES = "qualifies"


class EvidenceItem(BaseModel):
    """Raw conversational turn or document span anchoring a claim."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    scope: Scope = Field(default_factory=Scope)
    turn_id: str
    content: str
    speaker: str = "user"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    content_hash: Optional[str] = None


class EvidenceLink(BaseModel):
    """Associates an evidence item with a memory claim."""
    claim_id: str
    evidence_id: str
    link_type: EvidenceLinkType = EvidenceLinkType.SUPPORTS


class FactMetadata(BaseModel):
    source_interaction_id: str = "direct"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    extraction_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    evidence_ids: List[str] = Field(default_factory=list)


class AuditTombstone(BaseModel):
    """Non-PII audit tombstone retained after a verified privacy purge."""
    claim_id: str
    purged_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    audit_hash: str
    content_cleared: bool = True


class Fact(BaseModel):
    """
    Authoritative memory claim.
    Represents an evidence-grounded assertion with scope, status, modality, and bi-temporal intervals.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    scope: Scope = Field(default_factory=Scope)
    subject: str
    predicate: str
    object_: str
    status: ClaimStatus = ClaimStatus.ACTIVE
    modality: ClaimModality = ClaimModality.FACT
    claim_type: ClaimType = ClaimType.USER_REPORTED
    valid_time: Optional[TemporalInterval] = None
    system_time: TemporalInterval = Field(
        default_factory=lambda: TemporalInterval(valid_from=datetime.now(timezone.utc))
    )
    recorded_time: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: FactMetadata = Field(default_factory=FactMetadata)
    superseded_by: Optional[str] = None

    def supersede(self, new_fact_id: str, at_time: Optional[datetime] = None) -> "Fact":
        """Returns a new Fact instance marked as superseded by a newer claim."""
        ts = at_time or datetime.now(timezone.utc)
        updated_sys = self.system_time.model_copy(update={"valid_to": ts})
        return self.model_copy(
            update={
                "status": ClaimStatus.SUPERSEDED,
                "superseded_by": new_fact_id,
                "system_time": updated_sys,
            }
        )

    def dispute(self) -> "Fact":
        """Marks the claim as disputed due to unresolvable conflicting evidence."""
        return self.model_copy(update={"status": ClaimStatus.DISPUTED})

    def retract(self, at_time: Optional[datetime] = None) -> "Fact":
        """Marks the claim as retracted upon explicit denial."""
        ts = at_time or datetime.now(timezone.utc)
        updated_sys = self.system_time.model_copy(update={"valid_to": ts})
        return self.model_copy(
            update={"status": ClaimStatus.RETRACTED, "system_time": updated_sys}
        )

    def expire(self, at_time: Optional[datetime] = None) -> "Fact":
        """Marks a temporary claim or plan as expired."""
        ts = at_time or datetime.now(timezone.utc)
        updated_sys = self.system_time.model_copy(update={"valid_to": ts})
        return self.model_copy(
            update={"status": ClaimStatus.EXPIRED, "system_time": updated_sys}
        )

    def forget(self) -> "Fact":
        """
        Marks the claim as forgotten for privacy/GDPR compliance.
        Permanently redacts all personal content strings (subject, predicate, object)
        while preserving non-PII tombstone state.
        """
        ts = datetime.now(timezone.utc)
        raw_text = f"{self.subject}:{self.predicate}:{self.object_}:{self.id}"
        audit_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        updated_sys = self.system_time.model_copy(update={"valid_to": ts})
        return self.model_copy(
            update={
                "subject": "[REDACTED]",
                "predicate": "[REDACTED]",
                "object_": "[REDACTED]",
                "status": ClaimStatus.FORGOTTEN,
                "system_time": updated_sys,
                "superseded_by": None,
            }
        )


# Public domain aliases
MemoryClaim = Fact


class InspectionResult(BaseModel):
    """Detailed inspection packet for a memory claim including evidence and revision lineage."""
    claim: Fact
    evidence: List[EvidenceItem] = Field(default_factory=list)
    revision_history: List[Fact] = Field(default_factory=list)


class ExportData(BaseModel):
    """Structured portable export packet of user memories and provenance."""
    version: str = "1.0"
    exported_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    scope: Scope
    total_claims: int
    claims: List[Dict[str, Any]]
