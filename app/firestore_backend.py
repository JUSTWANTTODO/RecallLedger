# Copyright 2026 Google LLC
"""Firestore backend for RecallLedger verified facts catalog.

Provides tools for reading and writing verified facts, preferences, and claims
to Google Cloud Firestore with hardcoded project ID for Agent Platform deployment.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from google.cloud import firestore

# Hardcoded project ID as required for Agent Platform deployment:
# On Agent Platform, google.auth.default() or GOOGLE_CLOUD_PROJECT return the project number,
# which breaks Firestore SDK initialization.
PROJECT_ID = "qwiklabs-gcp-04-4c444f47a22e"
COLLECTION_NAME = "verified_facts"

_db: Optional[firestore.Client] = None


def get_firestore_client() -> firestore.Client:
    """Get or initialize the Firestore client singleton."""
    global _db
    if _db is None:
        _db = firestore.Client(project=PROJECT_ID)
    return _db


def get_verified_fact(claim_id: str) -> Dict[str, Any]:
    """Retrieve a single verified fact or claim from Firestore by claim_id.

    Args:
        claim_id: Unique identifier of the claim/fact to retrieve.

    Returns:
        A dictionary of fact details if found, or an error status dictionary.
    """
    try:
        db = get_firestore_client()
        doc_ref = db.collection(COLLECTION_NAME).document(claim_id)
        doc = doc_ref.get()
        if not doc.exists:
            return {"error": f"Fact with claim_id '{claim_id}' not found in Firestore."}
        data = doc.to_dict()
        data["claim_id"] = doc.id
        return data
    except Exception as e:
        return {"error": f"Failed to retrieve fact from Firestore: {str(e)}"}


def list_verified_facts(status: str = "active", scope: str = "") -> List[Dict[str, Any]]:
    """List verified facts from Firestore, optionally filtered by status and scope.

    Args:
        status: Lifecycle status filter (e.g. 'active', 'superseded', 'disputed', or 'all').
        scope: Optional scope identifier filter (e.g. 'project_alpha', 'user_prefs').

    Returns:
        List of matching verified fact records.
    """
    try:
        db = get_firestore_client()
        query = db.collection(COLLECTION_NAME)
        if status and status.lower() != "all":
            query = query.where(filter=firestore.FieldFilter("status", "==", status.lower()))
        if scope:
            query = query.where(filter=firestore.FieldFilter("scope", "==", scope))

        docs = query.stream()
        results = []
        for doc in docs:
            item = doc.to_dict()
            item["claim_id"] = doc.id
            results.append(item)
        return results
    except Exception as e:
        return [{"error": f"Failed to list facts from Firestore: {str(e)}"}]


def store_verified_fact(
    claim_id: str,
    subject: str,
    predicate: str,
    object_value: str,
    display_text: str,
    status: str = "active",
    confidence: float = 0.95,
    scope: str = "default",
    source_evidence: str = "",
    valid_from: str = "",
) -> Dict[str, Any]:
    """Store or update a verified fact in Firestore.

    Args:
        claim_id: Unique identifier for the claim (e.g. 'claim_001').
        subject: Subject entity of the claim (e.g. 'user', 'database').
        predicate: Predicate or relationship (e.g. 'preferred_language', 'database_engine').
        object_value: Value or entity object (e.g. 'Python 3.13', 'Firestore').
        display_text: Human-readable representation of the fact.
        status: Lifecycle status ('active', 'superseded', 'disputed').
        confidence: Calibrated confidence score (0.0 to 1.0).
        scope: Scope boundary ('user_prefs', 'project_alpha', 'default').
        source_evidence: Supporting evidence citation or summary.
        valid_from: Date/timestamp string from which the fact is valid.

    Returns:
        Status dictionary confirming persistence.
    """
    try:
        db = get_firestore_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {
            "claim_id": claim_id,
            "subject": subject,
            "predicate": predicate,
            "object_value": object_value,
            "display_text": display_text,
            "status": status.lower(),
            "confidence": confidence,
            "scope": scope,
            "source_evidence": source_evidence,
            "valid_from": valid_from or now_iso,
            "updated_at": now_iso,
        }
        doc_ref = db.collection(COLLECTION_NAME).document(claim_id)
        doc_ref.set(payload)
        return {"status": "success", "claim_id": claim_id, "data": payload}
    except Exception as e:
        return {"error": f"Failed to store fact in Firestore: {str(e)}"}
