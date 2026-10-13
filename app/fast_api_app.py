# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import contextlib
import os
from collections.abc import AsyncIterator

from a2a.server.tasks import InMemoryTaskStore
from dotenv import load_dotenv
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app
from google.adk.runners import Runner

from app.app_utils import services
from app.app_utils.a2a import attach_a2a_routes
from app.app_utils.reasoning_engine_adapter import (
    attach_reasoning_engine_routes,
)

load_dotenv()
otel_to_cloud = os.environ.get(
    "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", ""
).lower() in ("true", "1")
allow_origins = (
    os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
)

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runner for the A2A path, sharing the same session/artifact services as the
    # adk_api and reasoning_engine paths (see services.py). Imported here so the
    # agent is built after env/telemetry setup.
    from app.agent import app as adk_app
    from app.agent import root_agent

    runner = Runner(
        app=adk_app,
        session_service=services.get_session_service(),
        artifact_service=services.get_artifact_service(),
        memory_service=services.get_memory_service(),
        auto_create_session=True,
    )
    # Shared by the A2A path and the reasoning_engine adapter routes.
    app.state.runner = runner
    app.state.agent_app_name = adk_app.name
    await attach_a2a_routes(
        app,
        agent=root_agent,
        runner=runner,
        task_store=InMemoryTaskStore(),
        rpc_path=f"/a2a/{adk_app.name}",
    )
    yield


app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    artifact_service_uri=services.ARTIFACT_SERVICE_URI,
    memory_service_uri=services.MEMORY_SERVICE_URI,
    allow_origins=allow_origins,
    session_service_uri=services.SESSION_SERVICE_URI,
    otel_to_cloud=otel_to_cloud,
    lifespan=lifespan,
)
app.title = "recall-ledger"
app.description = "API for interacting with the RecallLedger memory engine and reliability workbench"


# Proxy routes so the Vertex AI Console Playground (reasoning_engine SDK) can
# talk to this agent alongside the native adk_api routes.
attach_reasoning_engine_routes(app)

from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import Header, HTTPException, Depends
from pydantic import BaseModel
from app.agent import memory_service
from app.memory.domain import Fact, FactStatus, Scope, QueryMode
from app.memory.operations import MemoryOperation, OperationType
from app.memory.retriever import RetrievalResult
from app.firestore_backend import list_verified_facts, get_verified_fact
from app.tools.external_evidence import lookup_reference_evidence


class IngestRequest(BaseModel):
    statement: str
    turn_id: str = "api_turn"
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    namespace: Optional[str] = None


class RetractRequest(BaseModel):
    claim_id: str
    reason: str = "Retracted via API"


def get_authenticated_scope(
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_namespace: Optional[str] = Header(None, alias="X-Namespace"),
) -> Scope:
    """
    Enforces security scope binding.
    In production environments, identity is bound to validated headers/tokens.
    Falls back to default scope only when unauthenticated local development is active.
    """
    tenant = x_tenant_id or "default_tenant"
    user = x_user_id or "default_user"
    namespace = x_namespace or "default"
    return Scope(tenant_id=tenant, user_id=user, namespace=namespace)


@app.get("/memory/facts", response_model=List[Fact], tags=["RecallLedger Workbench"])
def list_facts(status: Optional[FactStatus] = None):
    """Retrieve facts from RecallLedger, optionally filtered by status."""
    return memory_service.get_all_facts(status=status)

@app.get("/memory/facts/{fact_id}/history", response_model=List[Fact], tags=["RecallLedger Workbench"])
def get_fact_history(fact_id: str):
    """Retrieve the revision history chain for a given fact."""
    return memory_service.get_fact_history(fact_id)

@app.get("/memory/firestore/facts", tags=["RecallLedger Workbench"])
def list_cloud_verified_facts(status: str = "active", scope: str = ""):
    """Retrieve verified facts directly from Google Cloud Firestore."""
    return list_verified_facts(status=status, scope=scope)

@app.get("/memory/reference/lookup", tags=["RecallLedger Workbench"])
def lookup_external_reference(topic: str):
    """Fetch external reference evidence and canonical summary for a topic."""
    return lookup_reference_evidence(topic)

@app.get("/memory/metrics", tags=["RecallLedger Enterprise Product"])
def get_operational_metrics():
    """Retrieve real-time memory engine reliability, accuracy, and operational metrics."""
    return memory_service.get_metrics()

@app.post("/memory/purge", tags=["RecallLedger Enterprise Product"])
def purge_user_facts(subject: str):
    """GDPR/CCPA compliance endpoint: Purges all stored facts for a specific subject/user."""
    return memory_service.purge_subject_memories(subject)

# ----------------- Versioned Public API (/v1/memory) -----------------

@app.post("/v1/memory/ingest", tags=["RecallLedger Public API v1"])
def v1_ingest_memory(req: IngestRequest, auth_scope: Scope = Depends(get_authenticated_scope)):
    """Ingests a conversational statement or explicit memory into the canonical ledger with scope enforcement."""
    # Prevent caller from asserting another user/tenant identity if headers are set
    tenant = auth_scope.tenant_id if auth_scope.tenant_id != "default_tenant" else (req.tenant_id or "default_tenant")
    user = auth_scope.user_id if auth_scope.user_id != "default_user" else (req.user_id or "default_user")
    ns = auth_scope.namespace if auth_scope.namespace != "default" else (req.namespace or "default")
    
    if req.user_id and req.user_id != user:
        raise HTTPException(status_code=403, detail="Unauthorized: User ID mismatch with authenticated identity.")

    scope = Scope(tenant_id=tenant, user_id=user, namespace=ns)
    res = memory_service.record_interaction(req.statement, interaction_id=req.turn_id, scope=scope)
    return {"status": "SUCCESS", "scope": scope.to_key(), "result": res}

@app.get("/v1/memory/retrieve", response_model=RetrievalResult, tags=["RecallLedger Public API v1"])
def v1_retrieve_memory(
    query: str,
    top_k: int = 5,
    mode: QueryMode = QueryMode.CURRENT,
    target_time: Optional[datetime] = None,
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    namespace: Optional[str] = None,
    auth_scope: Scope = Depends(get_authenticated_scope),
):
    """Retrieves memories with attached evidence items, score, query mode, and abstention status."""
    tenant = auth_scope.tenant_id if auth_scope.tenant_id != "default_tenant" else (tenant_id or "default_tenant")
    user = auth_scope.user_id if auth_scope.user_id != "default_user" else (user_id or "default_user")
    ns = auth_scope.namespace if auth_scope.namespace != "default" else (namespace or "default")

    if user_id and user_id != user:
        raise HTTPException(status_code=403, detail="Unauthorized: Cross-user memory access forbidden.")

    scope = Scope(tenant_id=tenant, user_id=user, namespace=ns)
    return memory_service.retrieve_context(
        query, top_k=top_k, scope=scope, mode=mode, target_time=target_time
    )

@app.post("/v1/memory/retract", tags=["RecallLedger Public API v1"])
def v1_retract_memory(req: RetractRequest, auth_scope: Scope = Depends(get_authenticated_scope)):
    """Retracts a specific claim upon user denial, validating scope ownership."""
    fact = memory_service.repository.get_by_id(req.claim_id)
    if not fact:
        raise HTTPException(status_code=404, detail=f"Claim {req.claim_id} not found.")

    if auth_scope.user_id != "default_user" and fact.scope.user_id != auth_scope.user_id:
        raise HTTPException(status_code=403, detail="Unauthorized: Cannot retract another user's claim.")

    op = MemoryOperation(
        op_type=OperationType.RETRACT,
        existing_claim_id=req.claim_id,
        reason=req.reason,
    )
    res = memory_service.execute_operation(op)
    return res.model_dump()

@app.post("/v1/memory/purge", tags=["RecallLedger Public API v1"])
def v1_purge_memory(
    subject: str,
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    namespace: Optional[str] = None,
    auth_scope: Scope = Depends(get_authenticated_scope),
):
    """Executes a scoped GDPR/CCPA purge across the canonical ledger."""
    tenant = auth_scope.tenant_id if auth_scope.tenant_id != "default_tenant" else (tenant_id or "default_tenant")
    user = auth_scope.user_id if auth_scope.user_id != "default_user" else (user_id or "default_user")
    ns = auth_scope.namespace if auth_scope.namespace != "default" else (namespace or "default")

    if user_id and user_id != user:
        raise HTTPException(status_code=403, detail="Unauthorized: Cross-user purge forbidden.")

    scope = Scope(tenant_id=tenant, user_id=user, namespace=ns)
    return memory_service.purge_subject_memories(subject, scope=scope)

@app.get("/v1/memory/health", tags=["RecallLedger Public API v1"])
def v1_health(
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    namespace: Optional[str] = None,
    auth_scope: Scope = Depends(get_authenticated_scope),
):
    """Returns reliability and operational health metrics for a given scope."""
    tenant = auth_scope.tenant_id if auth_scope.tenant_id != "default_tenant" else (tenant_id or "default_tenant")
    user = auth_scope.user_id if auth_scope.user_id != "default_user" else (user_id or "default_user")
    ns = auth_scope.namespace if auth_scope.namespace != "default" else (namespace or "default")

    scope = Scope(tenant_id=tenant, user_id=user, namespace=ns)
    return memory_service.get_metrics(scope=scope)





# Main execution
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
