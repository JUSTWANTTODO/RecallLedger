# Copyright 2026 Google LLC
"""Seed script for RecallLedger Firestore collection.

Hardcodes PROJECT_ID as a string to avoid project number issues on Agent Platform.
"""

import sys
from datetime import datetime, timezone
from google.cloud import firestore

PROJECT_ID = "qwiklabs-gcp-04-4c444f47a22e"
COLLECTION_NAME = "verified_facts"

SAMPLE_ITEMS = [
    {
        "claim_id": "claim_001",
        "subject": "user",
        "predicate": "prefers_response_style",
        "object_value": "concise_with_examples",
        "display_text": "The user prefers concise explanations with practical examples.",
        "status": "active",
        "confidence": 0.98,
        "scope": "user_preferences",
        "source_evidence": "User stated: 'I prefer concise explanations with practical examples' in session #1",
        "valid_from": "2026-10-10T08:00:00Z",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
    {
        "claim_id": "claim_002",
        "subject": "recall_ledger_service",
        "predicate": "primary_runtime_language",
        "object_value": "Python 3.13",
        "display_text": "RecallLedger backend service is built on Python 3.13.",
        "status": "active",
        "confidence": 1.0,
        "scope": "project_architecture",
        "source_evidence": "Defined in pyproject.toml and ADR-001 modular monolith specification",
        "valid_from": "2026-10-13T05:00:00Z",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
    {
        "claim_id": "claim_003",
        "subject": "persistence_layer",
        "predicate": "canonical_cloud_store",
        "object_value": "Google Cloud Firestore",
        "display_text": "RecallLedger uses Google Cloud Firestore for cloud-persisted verified facts.",
        "status": "active",
        "confidence": 0.99,
        "scope": "project_architecture",
        "source_evidence": "Configured with collection verified_facts in project qwiklabs-gcp-04-4c444f47a22e",
        "valid_from": "2026-10-13T06:30:00Z",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
    {
        "claim_id": "claim_004",
        "subject": "legacy_storage",
        "predicate": "temporary_local_cache",
        "object_value": "SQLite in-memory",
        "display_text": "Legacy in-memory SQLite store has been superseded by persistent storage.",
        "status": "superseded",
        "confidence": 0.90,
        "scope": "project_architecture",
        "source_evidence": "Pre-Phase 1 test fixtures",
        "valid_from": "2026-10-13T05:30:00Z",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
]


def seed_firestore():
    print(f"Connecting to Firestore for project: {PROJECT_ID}...")
    db = firestore.Client(project=PROJECT_ID)
    collection = db.collection(COLLECTION_NAME)

    for item in SAMPLE_ITEMS:
        doc_ref = collection.document(item["claim_id"])
        doc_ref.set(item)
        print(f"  [+] Seeded: {item['claim_id']} ({item['subject']} -> {item['predicate']}: {item['object_value']})")

    print(f"Successfully seeded {len(SAMPLE_ITEMS)} items into collection '{COLLECTION_NAME}'!")


if __name__ == "__main__":
    seed_firestore()
