"""
Deterministic memory operation types and models for RecallLedger.
Defines explicit lifecycle mutations: ADD, ATTACH_EVIDENCE, SUPERSEDE,
DISPUTE, RETRACT, EXPIRE, and FORGET.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from recallledger.domain import ClaimStatus, Fact, Scope


class OperationType(str, Enum):
    ADD = "add"
    ATTACH_EVIDENCE = "attach_evidence"
    SUPERSEDE = "supersede"
    DISPUTE = "dispute"
    RETRACT = "retract"
    EXPIRE = "expire"
    FORGET = "forget"
    NOOP = "noop"


class MemoryOperation(BaseModel):
    op_type: OperationType
    scope: Scope = Field(default_factory=Scope)
    target_claim: Optional[Fact] = None
    existing_claim_id: Optional[str] = None
    evidence_id: Optional[str] = None
    reason: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class OperationResult(BaseModel):
    success: bool
    operation: OperationType
    claim: Optional[Fact] = None
    affected_claim_ids: List[str] = Field(default_factory=list)
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
