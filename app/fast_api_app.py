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

from typing import Optional, List, Dict, Any
from app.agent import memory_service
from app.memory.domain import Fact, FactStatus
from app.firestore_backend import list_verified_facts, get_verified_fact
from app.tools.external_evidence import lookup_reference_evidence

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



# Main execution
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
