#!/usr/bin/env python3
"""
Toy Agent Integration Example using RecallLedger.
This runnable script demonstrates how a developer integrates RecallLedger
into any custom AI agent framework without requiring an LLM API key or cloud credentials.
"""

import os
from typing import Optional
from recallledger import RecallLedger, RetrievalStatus


class ToyAgent:
    """A simple agent backed by RecallLedger long-term memory."""

    def __init__(self, db_path: str = "./toy_agent_memory.db", user_id: str = "alice"):
        self.user_id = user_id
        self.memory = RecallLedger(db_path=db_path)

    def hear(self, text: str) -> None:
        """Processes and stores user input in long-term memory."""
        print(f"User: '{text}'")
        res = self.memory.add(text=text, user_id=self.user_id)
        print(f"Agent (Internal Memory Update): {res}\n")

    def answer(self, question: str) -> str:
        """Retrieves memories, verifies evidence, and formulates an grounded answer or abstains."""
        print(f"User: '{question}'")
        retrieval = self.memory.retrieve_context(query=question, user_id=self.user_id)

        if retrieval.status == RetrievalStatus.ABSTAIN:
            reply = "I don't have enough verified evidence in my memory to answer that."
            print(f"Agent: {reply} [Grounded Abstention: status={retrieval.status.value}]\n")
            return reply

        top_claim = retrieval.memories[0].claim
        evidence_snippet = (
            retrieval.memories[0].evidence_items[0].content
            if retrieval.memories[0].evidence_items
            else "N/A"
        )

        reply = f"Based on your statement that '{evidence_snippet}', you {top_claim.predicate} {top_claim.object_}."
        print(f"Agent: {reply}")
        print(f"       [Grounding: claim_id={top_claim.id[:8]}... score={retrieval.memories[0].score}]\n")
        return reply

    def close(self) -> None:
        self.memory.close()


def main():
    db_file = "./toy_agent_memory.db"
    if os.path.exists(db_file):
        os.remove(db_file)

    print("=== Toy Agent with RecallLedger Long-Term Memory ===\n")
    agent = ToyAgent(db_path=db_file, user_id="alice")

    try:
        # Turn 1: Learning user preferences
        agent.hear("I like black coffee.")

        # Turn 2: Querying the learned preference
        agent.answer("What kind of coffee do I like?")

        # Turn 3: Contradiction / Evolution
        agent.hear("I used black coffee before; now I prefer matcha latte.")

        # Turn 4: Querying updated preference
        agent.answer("What do I prefer to drink?")

        # Turn 5: Unsupported query (Agent must abstain)
        agent.answer("Where was I born?")

    finally:
        agent.close()
        if os.path.exists(db_file):
            os.remove(db_file)


if __name__ == "__main__":
    main()
