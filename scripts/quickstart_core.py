#!/usr/bin/env python3
"""
RecallLedger Zero-Cloud Quickstart.
Demonstrates framework-neutral memory ingestion, conflict resolution,
evidence provenance tracking, and GDPR purge with standard Python library.
"""

import sys
import os

# Ensure recall-ledger root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.memory.client import RecallLedgerClient
from app.memory.domain import Scope


def main():
    print("==================================================")
    print(" RecallLedger — Framework-Neutral Core Quickstart ")
    print("==================================================")

    # 1. Initialize client with local in-memory SQLite store
    client = RecallLedgerClient(db_path=":memory:")
    scope = Scope(tenant_id="acme_corp", user_id="alice", namespace="preferences")
    print(f"\n[1] Initialized RecallLedger in scope: {scope.to_key()}")

    # 2. Ingest initial assertion
    turn_1 = "I live in Boston."
    res1 = client.ingest(turn_1, interaction_id="turn_001", scope=scope)
    print(f"[2] Ingested Turn 1: '{turn_1}' -> {res1}")

    # 3. Retrieve context with provenance
    retrieval_1 = client.retrieve_context("Where do I live?", scope=scope)
    print(f"\n[3] Retrieval 1 Status: {retrieval_1.status.value}")
    for rm in retrieval_1.memories:
        print(f"    - Claim: {rm.claim.subject} {rm.claim.predicate} {rm.claim.object_}")
        print(f"      Score: {rm.score}")
        print(f"      Status: {rm.claim.status.value}")
        print(f"      Evidence count: {len(rm.evidence_items)}")
        for ev in rm.evidence_items:
            print(f"        * Evidence [{ev.turn_id}]: \"{ev.content}\" (timestamp: {ev.timestamp.isoformat()})")

    # 4. Ingest conflicting update (moved to Chicago)
    turn_2 = "I moved to Chicago."
    res2 = client.ingest(turn_2, interaction_id="turn_002", scope=scope)
    print(f"\n[4] Ingested Turn 2 (Correction): '{turn_2}' -> {res2}")

    # 5. Retrieve after update — verify Boston is NOT returned as active
    retrieval_2 = client.retrieve_context("Where do I live?", scope=scope)
    print(f"\n[5] Retrieval 2 Status: {retrieval_2.status.value}")
    for rm in retrieval_2.memories:
        print(f"    - Claim: {rm.claim.subject} {rm.claim.predicate} {rm.claim.object_} (Status: {rm.claim.status.value})")

    # 6. Inspect Revision Lineage
    latest_claim = retrieval_2.memories[0].claim
    all_facts = client.service.get_all_facts(scope=scope)
    initial_fact = next(f for f in all_facts if f.object_ == "Boston")
    history = client.get_history(initial_fact.id)
    print(f"\n[6] Revision Lineage from Initial Fact ({initial_fact.id[:8]}...):")
    for step, h in enumerate(history):
        print(f"    Step {step+1}: {h.subject} {h.predicate} {h.object_} | Status: {h.status.value} | Superseded by: {h.superseded_by}")

    # 7. Metrics & Health
    metrics = client.health(scope=scope)
    print(f"\n[7] Health Metrics: {metrics}")

    # 8. Privacy Purge (Right to be Forgotten)
    purge_res = client.purge("User", scope=scope)
    print(f"\n[8] Purge Result: {purge_res}")

    post_purge = client.retrieve_context("Where do I live?", scope=scope)
    print(f"    Post-Purge Retrieval Status: {post_purge.status.value} (Found {len(post_purge.memories)} active memories)")

    print("\n✓ Quickstart completed successfully with ZERO external cloud dependencies!")


if __name__ == "__main__":
    main()
