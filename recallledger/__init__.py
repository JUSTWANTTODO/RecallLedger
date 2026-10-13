"""
RecallLedger: Pluggable, evidence-grounded long-term memory engine for AI agents.
"""

from recallledger.client import RecallLedger, RecallLedgerClient
from recallledger.domain import (
    AuditTombstone,
    ClaimModality,
    ClaimStatus,
    ClaimType,
    EvidenceItem,
    EvidenceLink,
    EvidenceLinkType,
    ExportData,
    Fact,
    FactMetadata,
    FactStatus,
    InspectionResult,
    MemoryClaim,
    PropertyCardinality,
    QueryMode,
    Scope,
    TemporalInterval,
)
from recallledger.operations import (
    MemoryOperation,
    OperationResult,
    OperationType,
)
from recallledger.retriever import (
    RetrievalResult,
    RetrievalStatus,
    RetrievedMemory,
)
from recallledger.service import RecallLedgerService

__version__ = "0.1.0"

__all__ = [
    "RecallLedger",
    "RecallLedgerClient",
    "RecallLedgerService",
    "Scope",
    "Fact",
    "MemoryClaim",
    "FactStatus",
    "ClaimStatus",
    "ClaimModality",
    "ClaimType",
    "PropertyCardinality",
    "QueryMode",
    "TemporalInterval",
    "EvidenceItem",
    "EvidenceLink",
    "EvidenceLinkType",
    "AuditTombstone",
    "InspectionResult",
    "ExportData",
    "RetrievalResult",
    "RetrievedMemory",
    "RetrievalStatus",
    "MemoryOperation",
    "OperationResult",
    "OperationType",
    "__version__",
]
