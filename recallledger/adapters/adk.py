"""
Google ADK Memory Service Adapter for RecallLedger.
Provides standard BaseMemoryService implementation for native ADK agent runtimes.
Requires `pip install recallledger[adk]`.
"""

from typing import Any, Mapping, Optional, Sequence
from datetime import datetime, timezone

try:
    from google.adk.memory import BaseMemoryService
    from google.adk.memory.base_memory_service import SearchMemoryResponse
    from google.adk.memory.memory_entry import MemoryEntry
    from google.adk.sessions import Session
    from google.adk.events import Event
    from google.genai import types
    ADK_AVAILABLE = True
except ImportError:
    BaseMemoryService = object  # type: ignore
    SearchMemoryResponse = None  # type: ignore
    MemoryEntry = None  # type: ignore
    Session = None  # type: ignore
    Event = None  # type: ignore
    types = None  # type: ignore
    ADK_AVAILABLE = False

from recallledger.domain import Scope
from recallledger.service import RecallLedgerService


class RecallLedgerADKMemoryService(BaseMemoryService):
    """
    Adapter implementing Google ADK's BaseMemoryService on top of RecallLedger.
    Enables native ADK agents to use RecallLedger for bi-temporal, evidence-grounded memory.
    """

    def __init__(self, service: Optional[RecallLedgerService] = None):
        if not ADK_AVAILABLE:
            raise ImportError(
                "google-adk is required to use RecallLedgerADKMemoryService. "
                "Install it via `pip install recallledger[adk]`."
            )
        self.service = service or RecallLedgerService()

    def search_memory(
        self, *, app_name: str, user_id: str, query: str
    ) -> SearchMemoryResponse:
        """Searches memory for relevant claims matching the user and query."""
        scope = Scope(tenant_id=app_name, user_id=user_id)
        result = self.service.retrieve_context(query, scope=scope)

        entries = []
        for rm in result.memories:
            fact = rm.claim
            fact_summary = f"{fact.subject} {fact.predicate} {fact.object_}"
            content = types.Content(
                parts=[types.Part.from_text(text=fact_summary)]
            )
            entry = MemoryEntry(
                content=content,
                custom_metadata={
                    "claim_id": fact.id,
                    "status": fact.status.value,
                    "modality": fact.modality.value,
                    "score": rm.score,
                    "valid_from": fact.valid_time.valid_from.isoformat() if fact.valid_time and fact.valid_time.valid_from else None,
                    "valid_to": fact.valid_time.valid_to.isoformat() if fact.valid_time and fact.valid_time.valid_to else None,
                },
                id=fact.id,
                author="RecallLedger",
                timestamp=fact.recorded_time.isoformat(),
            )
            entries.append(entry)

        return SearchMemoryResponse(memories=entries)

    def add_session_to_memory(self, session: Session) -> None:
        """Ingests all turns from an ADK Session into RecallLedger."""
        app_name = getattr(session, "app_name", "adk_app")
        user_id = getattr(session, "user_id", "default_user")
        scope = Scope(tenant_id=app_name, user_id=user_id)

        events = getattr(session, "events", [])
        for ev in events:
            author = getattr(ev, "author", "user")
            content = getattr(ev, "content", None)
            if not content:
                continue

            texts = []
            parts = getattr(content, "parts", [])
            for p in parts:
                txt = getattr(p, "text", None)
                if txt:
                    texts.append(txt)

            if texts:
                full_text = " ".join(texts)
                self.service.record_interaction(
                    text=full_text,
                    interaction_id=getattr(session, "id", "session_turn"),
                    scope=scope,
                    speaker=author,
                )

    def add_events_to_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        events: Sequence[Event],
        session_id: Optional[str] = None,
        custom_metadata: Optional[Mapping[str, object]] = None,
    ) -> None:
        """Ingests a sequence of ADK events into RecallLedger."""
        scope = Scope(tenant_id=app_name, user_id=user_id)
        for ev in events:
            author = getattr(ev, "author", "user")
            content = getattr(ev, "content", None)
            if not content:
                continue
            texts = [
                getattr(p, "text", "")
                for p in getattr(content, "parts", [])
                if getattr(p, "text", None)
            ]
            if texts:
                self.service.record_interaction(
                    text=" ".join(texts),
                    interaction_id=session_id or "event_batch",
                    scope=scope,
                    speaker=author,
                )

    def add_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        memories: Sequence[MemoryEntry],
        custom_metadata: Optional[Mapping[str, object]] = None,
    ) -> None:
        """Ingests explicit MemoryEntry records into RecallLedger."""
        scope = Scope(tenant_id=app_name, user_id=user_id)
        for mem in memories:
            texts = [
                getattr(p, "text", "")
                for p in getattr(mem.content, "parts", [])
                if getattr(p, "text", None)
            ]
            if texts:
                self.service.record_interaction(
                    text=" ".join(texts),
                    interaction_id=mem.id or "explicit_memory",
                    scope=scope,
                    speaker=mem.author or "user",
                )
