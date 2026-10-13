# Copyright 2026 Google LLC
import pytest
from app.firestore_backend import get_verified_fact, list_verified_facts
from app.tools.external_evidence import lookup_reference_evidence


def test_firestore_seeded_read():
    """Verify that the seeded items can be read from Firestore."""
    fact = get_verified_fact("claim_001")
    assert "error" not in fact
    assert fact["claim_id"] == "claim_001"
    assert fact["subject"] == "user"

    all_facts = list_verified_facts(status="active")
    assert len(all_facts) >= 1
    assert any(f["claim_id"] == "claim_001" for f in all_facts)


def test_external_reference_evidence_lookup():
    """Verify that lookup_reference_evidence returns valid structure for a known topic."""
    result = lookup_reference_evidence("Python (programming language)")
    assert result.get("status") == "found"
    assert "Python" in result.get("title", "")
    assert len(result.get("extract", "")) > 10


def test_external_reference_evidence_empty():
    """Verify handling of empty query."""
    result = lookup_reference_evidence("")
    assert "error" in result
