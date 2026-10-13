# Copyright 2026 Google LLC
"""External free evidence lookup tool for RecallLedger.

Uses the public Wikimedia/Wikipedia REST API (free, zero API key required)
to provide external ground-truth lookup and empirical evidence verification
for claims, entity definitions, and knowledge items.
"""

import json
import urllib.parse
import urllib.request
from typing import Any, Dict


def lookup_reference_evidence(topic: str) -> Dict[str, Any]:
    """Looks up authoritative reference information and factual summaries from Wikipedia.

    Use this tool to fact-check external claims, verify entity names, or obtain
    independent evidence to ground memory items.

    Args:
        topic: The topic, entity, or concept to look up (e.g., 'Python (programming language)', 'Gemini (language model)').

    Returns:
        A dictionary containing canonical title, description, summary extract,
        page URL, and revision timestamp for evidence citation.
    """
    if not topic or not topic.strip():
        return {"error": "Topic query cannot be empty."}

    clean_topic = topic.strip().replace(" ", "_")
    encoded_topic = urllib.parse.quote(clean_topic)
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded_topic}"

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "RecallLedger-FactEngine/1.0 (https://github.com/build-with-gemini; fact-checking)",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status != 200:
                return {"error": f"Reference lookup failed with status code {response.status}"}
            data = json.loads(response.read().decode("utf-8"))
            return {
                "status": "found",
                "title": data.get("title", ""),
                "description": data.get("description", ""),
                "extract": data.get("extract", ""),
                "canonical_url": data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                "timestamp": data.get("timestamp", ""),
                "source": "Wikipedia Public REST API",
            }
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"status": "not_found", "message": f"No direct reference article found for '{topic}'."}
        return {"error": f"HTTP error during reference lookup: {e.code} {e.reason}"}
    except Exception as e:
        return {"error": f"Failed to query reference API: {str(e)}"}
