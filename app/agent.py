# ruff: noqa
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

import datetime
from zoneinfo import ZoneInfo

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps import App
from google.adk.code_executors import AgentEngineSandboxCodeExecutor
from google.adk.models import Gemini
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types

from a2ui.schema.manager import A2uiSchemaManager
from a2ui.basic_catalog.provider import BasicCatalog
from app.a2ui_utils import a2ui_callback

from app.memory.service import RecallLedgerService
from app.firestore_backend import (
    get_verified_fact,
    list_verified_facts,
    store_verified_fact,
)
from app.tools.external_evidence import lookup_reference_evidence


MODEL = "gemini-3.8-flash"

# Instantiate RecallLedger memory service
memory_service = RecallLedgerService()


def recall_memory(query: str) -> str:
    """Queries the RecallLedger long-conversation memory engine for active facts.

    Args:
        query: What facts or concepts to search for.

    Returns:
        A list of active, non-superseded remembered facts relevant to the query.
    """
    return memory_service.query_facts(query)


def store_memory(statement: str) -> str:
    """Stores information in the RecallLedger memory engine with automatic contradiction resolution.

    Args:
        statement: A statement containing facts about the user, preferences, or environment.

    Returns:
        Status of the recorded memory, including any superseded historical facts.
    """
    return memory_service.record_interaction(statement)


def get_weather(query: str) -> str:
    """Simulates a web search. Use it get information on weather.

    Args:
        query: A string containing the location to get weather information for.

    Returns:
        A string with the simulated weather information for the queried location.
    """
    if "sf" in query.lower() or "san francisco" in query.lower():
        return "It's 60 degrees and foggy."
    return "It's 90 degrees and sunny."


def get_current_time(query: str) -> str:
    """Simulates getting the current time for a city.

    Args:
        city: The name of the city to get the current time for.

    Returns:
        A string with the current time information.
    """
    if "sf" in query.lower() or "san francisco" in query.lower():
        tz_identifier = "America/Los_Angeles"
    else:
        return f"Sorry, I don't have timezone information for query: {query}."

    tz = ZoneInfo(tz_identifier)
    now = datetime.datetime.now(tz)
    return f"The current time for query {query} is {now.strftime('%Y-%m-%d %H:%M:%S %Z%z')}"


# Agent Engine Code Execution Sandbox
SANDBOX_RESOURCE_NAME = "projects/475373053521/locations/us-east1/reasoningEngines/2522065269350727680/sandboxEnvironments/3180289004830457856"
AGENT_ENGINE_RESOURCE_NAME = "projects/475373053521/locations/us-east1/reasoningEngines/2522065269350727680"

sandbox_executor = AgentEngineSandboxCodeExecutor(
    sandbox_resource_name=SANDBOX_RESOURCE_NAME,
    agent_engine_resource_name=AGENT_ENGINE_RESOURCE_NAME,
)

# WRITE: after each turn, send the session to Memory Bank for extraction.
async def generate_memories_callback(callback_context: CallbackContext):
    try:
        await callback_context.add_session_to_memory()
    except Exception:
        # Memory service is optional in standalone unit test runners
        pass
    return None


schema_manager = A2uiSchemaManager(
    version="0.8",
    catalogs=[BasicCatalog.get_config("0.8")],
)

instruction = schema_manager.generate_system_prompt(
    role_description=(
        "You are a helpful AI assistant equipped with RecallLedger, a reliable long-conversation memory engine. "
        "You remember the user's stated preferences, facts, and crucially all user allergies from previous conversations and use them to personalize your responses. "
        "Always ensure all user allergies are remembered across conversations and respected in your advice. "
        "Use `recall_memory` to recall active facts about the user, and `store_memory` when the user shares personal facts or updates. "
        "Use `list_verified_facts`, `get_verified_fact`, and `store_verified_fact` to inspect or persist claims in the Firestore verified facts catalog. "
        "Use `lookup_reference_evidence` to fact-check entity definitions and external claims against authoritative references. "
        "When performing complex calculations, timestamp conversions, or data validations, write Python code to execute in the secure sandbox."
    ),
    workflow_description="Analyze the request and return structured UI when appropriate.",
    ui_description=(
        "Keep every surface tiny and flat: ONE Card > ONE Column > a few Text rows. "
        "Never nest a Card inside a Card. "
        "Use ONLY these components: Card, Column, Row, Text, and Image. Do not use "
        "Table or Heading (unsupported), or Buttons, actions, or forms (they do "
        "nothing in adk web). "
        "You may include one Image component, but only when you have a public https "
        "URL for the image (for example the URL an image tool returns after uploading "
        "to a public bucket). Set the Image url to that exact https link, for example "
        "{\"Image\": {\"url\": {\"literalString\": \"https://...\"}}}. Never point an "
        "Image at a bare filename, an artifact name, or a non-http(s) path. If you do "
        "not have a public URL, add a short Text line noting the image instead. "
        "No markdown in text; use the usageHint property ('h1', 'h2', 'body') for "
        "headings and emphasis. "
        "Output ONLY the raw A2UI JSON array — no prose, and never wrap it in "
        "<a2a_datapart_json> tags or 'kind'/'data'/'metadata' objects."
    ),
    include_schema=True,
    include_examples=True,
)

root_agent = Agent(
    name="root_agent",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    code_executor=sandbox_executor,
    instruction=instruction,
    tools=[
        PreloadMemoryTool(),
        recall_memory,
        store_memory,
        get_verified_fact,
        list_verified_facts,
        store_verified_fact,
        lookup_reference_evidence,
        get_weather,
        get_current_time,
    ],
    after_model_callback=a2ui_callback,
    after_agent_callback=generate_memories_callback,
)

app = App(
    root_agent=root_agent,
    name="app",
)
