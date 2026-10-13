# RecallLedger

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)

**RecallLedger** is a pluggable, evidence-grounded long-term memory engine for AI applications and agents.

Most AI agent memory implementations rely solely on vector similarity search or unstructured conversational summaries. This leads to catastrophic hallucination: agents recall superseded or contradictory facts, confuse hypothetical plans with reality, invent answers when evidence is missing, and fail data privacy regulations because they cannot deterministically delete a user's data.

RecallLedger replaces fuzzy vector stores with an inspectable, bi-temporal, deterministic memory engine. Every memory claim is tied to verifiable evidence, classified by modality, tracked across time intervals, and auditable through an explicit revision history.

---

## Key Capabilities

1. **Deterministic Bi-Temporal Model**
   - **Valid Time**: The real-world window during which the statement was true (e.g., `2018-01-01` to `2022-12-31`).
   - **System Time**: The immutable transaction interval during which RecallLedger recorded and maintained the knowledge.
   - Supports 4 query modes: `CURRENT`, `AS_OF_VALID_TIME`, `AS_KNOWN_AT`, and `HISTORY`.

2. **Cardinality-Aware Conflict Resolution**
   - Distinguishes **single-valued properties** (e.g., `lives in`, `marital status`, `employer`) which automatically supersede previous entries upon contradiction, from **multi-valued properties** (e.g., `likes`, `speaks`, `hobbies`) which coexist gracefully.

3. **Assertion Modalities**
   - Distinguishes `FACT`, `PREFERENCE`, `PLAN`, `HYPOTHETICAL`, and `QUOTATION`.
   - A hypothetical statement ("*I might move to London*") or future plan will never overwrite an active residence fact ("*User lives in Boston*").

4. **Verifiable Provenance & Inspection**
   - Every claim links directly to immutable evidence items (conversation turn IDs, raw transcripts, speaker attribution).
   - Full inspection API exposes exactly *why* a claim was extracted and *what* evidence supports it.

5. **Grounded Abstention**
   - When asked a question lacking verifiable evidence, RecallLedger returns `ABSTAIN` with confidence diagnostics rather than returning low-confidence false positives.

6. **Right-to-be-Forgotten & GDPR Compliance**
   - Permanently redacts personal memory rows in-place, deletes linked raw evidence transcripts, and retains non-PII SHA-256 audit tombstones to prove compliance without retaining personal identifiable information.

7. **Zero Mandatory Cloud Dependencies**
   - Runs locally on SQLite with WAL mode, schema versioning, and zero external LLM API requirements for deterministic storage and extraction.
   - Optional adapters provide first-class integration with Google ADK, FastAPI, and Cloud runtimes.

---

## Quickstart (Under 10 Lines)

Install the package:
```bash
pip install recallledger
```

Use RecallLedger in any Python application:
```python
from recallledger import RecallLedger

with RecallLedger() as ledger:
    # 1. Ingest conversation turns or explicit claims
    ledger.add(text="I prefer oat milk in my latte.", user_id="user_123")

    # 2. Retrieve memories grounded in evidence
    memories = ledger.retrieve("What kind of milk do I like?", user_id="user_123")
    for mem in memories:
        print(f"Verified memory: {mem.subject} {mem.predicate} {mem.object_}")
```

---

## Command Line Interface (CLI)

RecallLedger includes a fast, discoverable CLI for testing, database maintenance, and inspection:

### 1. Initialize & Verify Database
```bash
# Initialize schema and verify SQLite WAL mode
recallledger init --db ./recallledger.db

# Run full diagnostics (schema version, connectivity, record counts)
recallledger doctor --db ./recallledger.db

# Output doctor diagnostics in JSON
recallledger doctor --db ./recallledger.db --json
```

### 2. Ingest Memory
```bash
# Ingest natural language turn
recallledger add --text "I live in Seattle." --user demo-user

# Ingest explicit claim with modality
recallledger add --subject "User" --predicate "prefers" --object "dark roast" --modality preference --user demo-user
```

### 3. Search & Retrieve
```bash
# Current active memories
recallledger search --query "Where do I live?" --user demo-user

# Historical lineage query
recallledger search --query "Where do I live?" --user demo-user --mode history

# Search with JSON output
recallledger search --query "coffee" --user demo-user --json
```

### 4. Inspect Claim & Evidence
```bash
# View claim metadata, timestamps, linked evidence, and revision lineage
recallledger inspect <claim-id>

# View full revision history chain
recallledger history <claim-id>
```

### 5. Portable Export & GDPR Compliance Purge
```bash
# Export user memories to standard portable JSON format
recallledger export --user demo-user --output ./demo-user-export.json

# Permanently purge user data (safeguarded confirmation required)
recallledger purge --user demo-user --yes
```

### 6. Run Deterministic Demo Suite
```bash
# Execute 7 sample scenarios verifying the entire lifecycle end-to-end
recallledger demo
```

---

## Architecture Overview

RecallLedger adheres to Ports and Adapters (Hexagonal) architecture:

```
┌─────────────────────────────────────────────────────────────┐
│                       Entrypoints                           │
│   CLI (recallledger)  │  Python API  │  Optional REST / ADK │
└──────────────┬──────────────────┬─────────────────┬─────────┘
               │                  │                 │
┌──────────────▼──────────────────▼─────────────────▼─────────┐
│                    RecallLedger Service                     │
│  - Extraction   - Bi-temporal Resolution   - Retrieval      │
│  - Scope Filter - Grounded Abstention      - Audit / Purge  │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                  Canonical SQLite Repository                │
│  - PRAGMA user_version       - WAL Mode + Foreign Keys      │
│  - facts                     - evidence_items               │
│  - evidence_links            - audit_tombstones             │
└─────────────────────────────────────────────────────────────┘
```

- **Canonical Ledger**: SQLite serves as the durable single-machine source of truth.
- **Bi-Temporal Intervals**: Managed via `TemporalInterval(valid_from, valid_to)`.
- **Ports & Adapters**: Core models and logic depend only on `pydantic`. External frameworks (Google ADK, FastAPI) are isolated optional adapters.

---

## Examples

Runnable example scripts are located in `examples/`:

- **Toy Agent** (`examples/toy_agent.py`): Minimal framework-neutral AI agent demonstrating memory recording, retrieval, evidence-based reasoning, and grounded abstention without any external API keys.
- **Validation Suite** (`examples/demo_scenarios.py`): End-to-end execution of the 7 core memory scenarios.
- **Google ADK Adapter** (`examples/adk_agent_example.py`): Demonstration of plugging `RecallLedgerADKMemoryService` directly into native Google ADK agent sessions.

Run any example directly:
```bash
python examples/toy_agent.py
```

---

## Verification & Testing

RecallLedger includes a comprehensive test suite covering reliability benchmarks, API integration, and CLI operations:

```bash
# Run entire test suite
uv run pytest

# Run benchmarks only
uv run pytest tests/benchmarks/

# Run unit tests only
uv run pytest tests/unit/
```

---

## License

RecallLedger is licensed under the [Apache License, Version 2.0](LICENSE).
