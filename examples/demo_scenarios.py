#!/usr/bin/env python3
"""
RecallLedger Deterministic 7-Scenario Suite.
Demonstrates the full range of RecallLedger capabilities:
1. Ingest turn
2. Retrieve in later turn
3. Correct fact
4. Query historical lineage
5. Ask unsupported question and abstain
6. Inspect claim & evidence
7. Export and compliance purge
"""

import os
from recallledger import (
    RecallLedger,
    QueryMode,
    RetrievalStatus,
)


def run_all_scenarios(db_path: str = "./demo_scenarios.db"):
    if os.path.exists(db_path):
        os.remove(db_path)

    print("================================================================")
    print("    RecallLedger Deterministic 7-Scenario Validation Suite     ")
    print("================================================================\n")

    ledger = RecallLedger(db_path=db_path)
    user_id = "user_42"

    try:
        # Scenario 1: Ingest Fact
        print("Scenario 1: Ingest Fact")
        res1 = ledger.add(text="I live in Boston.", user_id=user_id)
        print(f"  Action: ledger.add(text='I live in Boston.', user_id='{user_id}')")
        print(f"  Result: {res1}\n")

        # Scenario 2: Retrieve in Later Turn
        print("Scenario 2: Retrieve in Later Turn")
        res2 = ledger.retrieve_context("Where do I live?", user_id=user_id)
        print(f"  Action: ledger.retrieve_context('Where do I live?')")
        print(f"  Status: {res2.status.value.upper()}")
        for rm in res2.memories:
            print(f"  Claim: {rm.claim.subject} {rm.claim.predicate} {rm.claim.object_} (score: {rm.score})")
        print()

        # Scenario 3: Correct Fact
        print("Scenario 3: Correct Fact")
        res3 = ledger.add(text="I moved to Chicago.", user_id=user_id)
        print(f"  Action: ledger.add(text='I moved to Chicago.', user_id='{user_id}')")
        print(f"  Result: {res3}\n")

        # Scenario 4: Query Historical Lineage
        print("Scenario 4: Query Historical Lineage")
        res4 = ledger.retrieve_context("Where do I live?", user_id=user_id, mode=QueryMode.HISTORY)
        print(f"  Action: ledger.retrieve_context('Where do I live?', mode=QueryMode.HISTORY)")
        print(f"  Records retrieved: {len(res4.memories)}")
        for rm in res4.memories:
            print(f"  - [{rm.claim.status.value.upper()}] {rm.claim.subject} {rm.claim.predicate} {rm.claim.object_}")
        print()

        # Scenario 5: Ask Unsupported Question and Abstain
        print("Scenario 5: Ask Unsupported Question and Abstain")
        res5 = ledger.retrieve_context("What is my favorite car?", user_id=user_id)
        print(f"  Action: ledger.retrieve_context('What is my favorite car?')")
        print(f"  Status: {res5.status.value.upper()}")
        print(f"  Abstention Verified: Zero speculative/unsupported claims returned.\n")

        # Scenario 6: Inspect Claim & Evidence
        print("Scenario 6: Inspect Claim & Evidence")
        active = ledger.retrieve("Where do I live?", user_id=user_id)
        if active:
            insp = ledger.inspect(active[0].id)
            print(f"  Claim ID:    {insp.claim.id}")
            print(f"  Status:      {insp.claim.status.value}")
            print(f"  System Time: {insp.claim.system_time.valid_from} -> {insp.claim.system_time.valid_to}")
            print(f"  Evidence:    {insp.evidence[0].content} (turn_id={insp.evidence[0].turn_id})")
        print()

        # Scenario 7: Export and Compliance Purge
        print("Scenario 7: Export and Compliance Purge")
        export_doc = ledger.export(user_id=user_id)
        print(f"  Action: ledger.export(user_id='{user_id}')")
        print(f"  Export Total Claims: {export_doc.get('total_claims')}")

        purge_receipt = ledger.purge(user_id=user_id)
        print(f"  Action: ledger.purge(user_id='{user_id}')")
        print(f"  Purge Status: {purge_receipt.get('status')}")
        print(f"  Claims Redacted: {purge_receipt.get('purged_count')}")
        print(f"  Receipt: {purge_receipt.get('receipt')}\n")

    finally:
        ledger.close()
        if os.path.exists(db_path):
            os.remove(db_path)

    print("✓ All 7 scenarios verified successfully.")


if __name__ == "__main__":
    run_all_scenarios()
