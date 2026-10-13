#!/usr/bin/env python3
"""
Example demonstrating how to plug RecallLedger into a Google ADK Agent.
Requires:
    pip install recallledger[adk]
"""

import os
from recallledger import RecallLedger
from recallledger.adapters.adk import RecallLedgerADKMemoryService


def main():
    print("=== Google ADK + RecallLedger Adapter Integration Example ===\n")
    db_path = "./adk_demo_memory.db"
    if os.path.exists(db_path):
        os.remove(db_path)

    # 1. Initialize RecallLedger
    ledger = RecallLedger(db_path=db_path)

    try:
        # 2. Wrap with the ADK BaseMemoryService adapter
        adk_memory_service = RecallLedgerADKMemoryService(service=ledger.service)
        print("✓ Successfully initialized RecallLedgerADKMemoryService adapter.")

        # 3. Simulate ADK Session ingestion
        ledger.add(text="I prefer window seats on flights.", user_id="traveler_1")
        print("✓ Ingested preference into RecallLedger via direct turn.")

        # 4. Search memory using ADK-standard API
        response = adk_memory_service.search_memory(
            app_name="default_tenant",
            user_id="traveler_1",
            query="flight seat preferences",
        )

        print(f"✓ ADK search_memory returned {len(response.memories)} memories:")
        for mem in response.memories:
            part_text = mem.content.parts[0].text if mem.content.parts else ""
            print(f"  - [{mem.author}] {part_text} (Score: {mem.custom_metadata.get('score')})")

    finally:
        ledger.close()
        if os.path.exists(db_path):
            os.remove(db_path)

    print("\n✓ ADK integration example completed successfully.")


if __name__ == "__main__":
    main()
