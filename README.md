# RecallLedger

[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)

**RecallLedger** is an inspectable, evidence-grounded long-term memory engine for AI applications and agents.

Traditional agent memory systems rely heavily on vector similarity search or unstructured conversational summaries. In production, this causes critical failures:
- **Catastrophic Memory Drift & Hallucination**: Outdated statements are retrieved alongside newer ones without temporal distinction.
- **Silent Contradictions**: When a user changes their preference or location, vector systems treat both contradictory facts as equally valid.
- **Modality Confusion**: Hypotheticals ("*I might move to London*") or future plans overwrite active facts ("*User lives in Boston*").
- **Missing Provenance**: Agents cannot verify *why* they know something or link back to the exact interaction turn.
- **Compliance & Privacy Violations**: Vector stores cannot cleanly execute GDPR "Right to be Forgotten" requests without losing vector index consistency or leaving ghost data.

RecallLedger solves this with a **deterministic, bi-temporal, evidence-grounded ledger**. Every claim is tied to immutable evidence spans, verified against assertion modality, resolved through predicate cardinality, and auditable through an explicit revision timeline.

---

## Core Logic & Principles

RecallLedger operates on foundational principles that guarantee correctness and traceability:

### 1. Deterministic Bi-Temporal Time Model
Every stored memory claim maintains two separate, explicit time dimensions:
- **Valid Time**: The real-world window during which the statement was true (e.g., from `2020-01-01` to `2024-06-30`).
- **System Time**: The immutable transaction interval during which the system recorded and maintained the knowledge.
- Four distinct query modes are supported:
  - `CURRENT`: Facts currently valid and active.
  - `AS_OF_VALID_TIME`: What was true at a specific moment in real-world time.
  - `AS_KNOWN_AT`: What the system believed at a specific transaction timestamp.
  - `HISTORY`: The complete revision lineage including superseded, retracted, and active versions.

### 2. Cardinality-Aware Conflict Resolution
Different properties have different semantic behaviors:
- **Single-Valued Predicates** (e.g., `lives in`, `marital status`, `employer`, `residence`): When a new valid claim arrives, older claims for the same subject-predicate are automatically marked as `SUPERSEDED`.
- **Multi-Valued Predicates** (e.g., `likes`, `speaks`, `hobbies`, `interested in`): Multiple claims coexist peacefully without overwriting each other.

### 3. Assertion Modalities & Epistemic Guardrails
Claims are classified by modality:
- `FACT`: Empirical reality observed or reported.
- `PREFERENCE`: Subjective preference or taste.
- `PLAN`: Intentions or future actions.
- `HYPOTHETICAL`: Speculative statements or conjectures.
- `QUOTATION`: Attributed quotations.

*Guardrail Rule*: A `PLAN` or `HYPOTHETICAL` statement will **never** supersede or overwrite an active `FACT`.

### 4. Grounded Provenance & Inspection
Every memory claim maintains bi-directional links to immutable `EvidenceItem` records containing:
- Raw conversation turn IDs and timestamps.
- Exact transcript snippets.
- Speaker attribution (`user` vs `agent`).
- Extraction confidence and SHA-256 content hashes.

### 5. Verifiable Grounded Abstention
When an agent is queried about a topic where no verified evidence exists, RecallLedger computes token and semantic relevance excluding generic stop words. If evidence is insufficient, it explicitly returns `ABSTAIN` rather than returning low-confidence false positives or guessing.

### 6. Irreversible Privacy Purge (GDPR / CCPA)
To comply with the Right-to-be-Forgotten:
- Personal memory claims are permanently redacted in-place (`[REDACTED]`).
- Raw conversation evidence items are deleted.
- Non-PII SHA-256 `AuditTombstone` records are retained to prove compliance while zero personal identifiable information remains.

---

## Architectural Components

RecallLedger is built using Clean Architecture (Ports and Adapters):

```
┌─────────────────────────────────────────────────────────────┐
│                       Entrypoints                           │
│   CLI (recallledger)  │  Python API  │  Optional REST / ADK │
└──────────────┬──────────────────┬─────────────────┬─────────┘
               │                  │                 │
┌──────────────▼──────────────────▼─────────────────▼─────────┐
│                    RecallLedger Service                     │
│  - Rule-Based Extraction       - Bitemporal Resolver        │
│  - Tiered Retriever            - Compliance Purge Manager   │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                  Canonical SQLite Repository                │
│  - PRAGMA user_version       - WAL Mode + Foreign Keys      │
│  - facts                     - evidence_items               │
│  - evidence_links            - audit_tombstones             │
└─────────────────────────────────────────────────────────────┘
```

1. **`recallledger.domain`**: Strongly-typed Pydantic domain models (`Fact`, `Scope`, `ClaimStatus`, `ClaimModality`, `TemporalInterval`, `EvidenceItem`, `AuditTombstone`, `InspectionResult`).
2. **`recallledger.ports`**: Abstract base classes defining clean decoupling contracts (`MemoryRepository`, `FactExtractor`, `FactResolverPort`, `MemoryRetrieverPort`).
3. **`recallledger.repository`**: SQLite canonical repository with schema versioning (`PRAGMA user_version = 1`), Write-Ahead Logging (`WAL`), bi-temporal indexes, inspection, and export.
4. **`recallledger.extractor`**: Deterministic rule-based extractor with speaker attribution and modality detection.
5. **`recallledger.resolver`**: Conflict resolver evaluating predicate cardinality, modality protection, and valid-time intervals.
6. **`recallledger.retriever`**: Tiered memory retriever supporting all 4 query modes, stop-word filtering, and grounded abstention.
7. **`recallledger.service`**: High-level orchestrator coordinating extraction, resolution, retrieval, export, diagnostics, and compliance purges.
8. **`recallledger.client`**: Clean developer client (`RecallLedger`) with context manager support.
9. **`recallledger.cli`**: Production-ready command line interface.
10. **`recallledger.adapters.adk`**: Google ADK adapter implementing `BaseMemoryService`.

---

## How to Use RecallLedger

### Method 1: In Python Code (Library API)

```python
from recallledger import RecallLedger, QueryMode, RetrievalStatus

# Use with context manager for automatic database management
with RecallLedger(db_path="./agent_memory.db") as ledger:
    # 1. Ingest a user statement
    ledger.add(text="I live in Boston.", user_id="alice")

    # 2. Retrieve memories with evidence
    result = ledger.retrieve_context(query="Where do I live?", user_id="alice")
    if result.status == RetrievalStatus.SUFFICIENT:
        claim = result.memories[0].claim
        print(f"Verified Fact: {claim.subject} {claim.predicate} {claim.object_}")
        print(f"Evidence: {result.memories[0].evidence_items[0].content}")

    # 3. Update / correct a fact
    ledger.add(text="I moved to Chicago.", user_id="alice")

    # 4. Query current state (returns Chicago)
    current = ledger.retrieve("Where do I live?", user_id="alice")
    print(f"Current residence: {current[0].object_}")  # Chicago

    # 5. Query historical lineage (returns both Chicago and superseded Boston)
    history = ledger.retrieve("Where do I live?", user_id="alice", mode=QueryMode.HISTORY)
    for mem in history:
        print(f"Lineage: [{mem.status.value}] {mem.object_}")

    # 6. Ask unsupported question (Agent abstains)
    unsupported = ledger.retrieve_context("What car do I drive?", user_id="alice")
    if unsupported.status == RetrievalStatus.ABSTAIN:
        print("Agent abtains: No verified evidence found.")
```

### Method 2: Command Line Interface (CLI)

```bash
# 1. Initialize and diagnose database
recallledger init --db ./my_memory.db
recallledger doctor --db ./my_memory.db

# 2. Ingest conversation turn
recallledger add --text "I live in Seattle." --user alice --db ./my_memory.db

# 3. Search memories
recallledger search --query "Where do I live?" --user alice --db ./my_memory.db

# 4. Inspect claim details and evidence provenance
recallledger inspect <claim-id> --db ./my_memory.db

# 5. Show revision history chain
recallledger history <claim-id> --db ./my_memory.db

# 6. Export user data to JSON
recallledger export --user alice --output ./alice_data.json --db ./my_memory.db

# 7. Permanently purge user data (GDPR)
recallledger purge --user alice --yes --db ./my_memory.db

# 8. Run 7-scenario end-to-end verification
recallledger demo
```

---

## Runnable Examples

Explore the `examples/` directory:
- **`examples/toy_agent.py`**: Runnable standalone agent demonstrating memory, reasoning, and abstention without external APIs.
- **`examples/demo_scenarios.py`**: Complete 7-scenario automated test flow.
- **`examples/adk_agent_example.py`**: Google ADK integration script.

Run any example:
```bash
python examples/toy_agent.py
```

---

## Verification & Test Suite

RecallLedger includes a rigorous test suite of 42 automated tests:

```bash
# Run all 42 tests
uv run pytest

# Run unit tests only
uv run pytest tests/unit/

# Run reliability benchmarks only
uv run pytest tests/benchmarks/
```

---

## License & Ownership

**Proprietary License - All Rights Reserved**

Copyright © 2026 **K. Sruthi** (GitHub: [@JUSTWANTTODO](https://github.com/JUSTWANTTODO)). All Rights Reserved.

This repository and software are private, proprietary, and confidential. Sole and exclusive ownership, copyright, title, and all intellectual property rights remain exclusively with K. Sruthi. Unauthorized copying, modification, distribution, or reproduction of this software via any medium is strictly prohibited. See [LICENSE](LICENSE) for full legal terms.
