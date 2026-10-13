# RecallLedger Examples

This directory contains standalone, runnable examples demonstrating how to use RecallLedger in real-world agent architectures.

## 1. Toy Agent (`toy_agent.py`)
A minimal, framework-neutral agent that runs without external LLMs, API keys, or cloud infrastructure.
- Ingests user statements into long-term memory.
- Retrieves memory context before answering.
- Demonstrates grounded answering with provenance links.
- Demonstrates grounded abstention (`ABSTAIN`) when queries lack evidence.

Run:
```bash
python examples/toy_agent.py
```

## 2. Deterministic Scenario Suite (`demo_scenarios.py`)
Executes the full 7-step deterministic validation suite covering:
1. Turn ingestion
2. Memory retrieval
3. Fact contradiction / supersession
4. Historical revision lineage
5. Grounded abstention
6. Evidence inspection
7. Export and compliance purge

Run:
```bash
python examples/demo_scenarios.py
# Or via CLI:
recallledger demo
```

## 3. Google ADK Agent Adapter (`adk_agent_example.py`)
Demonstrates how to plug RecallLedger into Google ADK runtimes using `RecallLedgerADKMemoryService`.
Requires: `pip install recallledger[adk]`

Run:
```bash
python examples/adk_agent_example.py
```
