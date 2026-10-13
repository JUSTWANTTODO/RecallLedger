import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class FactStatus(str, Enum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    FORGOTTEN = "forgotten"


class FactMetadata(BaseModel):
    source_interaction_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    extraction_confidence: float = Field(ge=0.0, le=1.0)


class Fact(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    subject: str
    predicate: str
    object_: str
    status: FactStatus = FactStatus.ACTIVE
    metadata: FactMetadata
    superseded_by: Optional[str] = None

    def supersede(self, new_fact_id: str) -> "Fact":
        """Returns a new Fact instance marked as superseded."""
        return self.model_copy(
            update={"status": FactStatus.SUPERSEDED, "superseded_by": new_fact_id}
        )
