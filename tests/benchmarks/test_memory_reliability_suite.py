"""
RecallLedger Reliability & Evaluation Benchmark Suite.
Validates extraction precision, provenance integrity, temporal reasoning,
stale-memory suppression, multi-tenant isolation, and GDPR purge compliance.
"""

from datetime import datetime, timezone
import pytest

from app.memory.client import RecallLedgerClient
from app.memory.domain import ClaimStatus, Fact, FactMetadata, Scope, TemporalInterval
from app.memory.retriever import RetrievalStatus


@pytest.fixture
def memory_client():
    """Isolated in-memory RecallLedger client fixture."""
    return RecallLedgerClient(db_path=":memory:")


def test_provenance_and_evidence_linking(memory_client):
    """Benchmark: Raw conversation evidence is preserved and linked to asserted claims."""
    scope = Scope(tenant_id="benchmark", user_id="user_alpha")
    turn_text = "I live in Seattle."
    ingest_res = memory_client.ingest(turn_text, interaction_id="turn_prov_001", scope=scope)
    assert "User lives in Seattle" in ingest_res

    context = memory_client.retrieve_context("Where do I live in Seattle?", scope=scope)
    assert context.status == RetrievalStatus.SUFFICIENT
    assert len(context.memories) >= 1

    memory = context.memories[0]
    assert memory.claim.object_ == "Seattle"
    assert len(memory.evidence_items) == 1
    evidence = memory.evidence_items[0]
    assert evidence.turn_id == "turn_prov_001"
    assert evidence.content == turn_text
    assert evidence.speaker == "user"


def test_stale_memory_suppression_rate(memory_client):
    """Benchmark: Stale (superseded) facts must never be retrieved as active."""
    scope = Scope(tenant_id="benchmark", user_id="user_beta")
    
    # Step 1: Ingest initial preference
    memory_client.ingest("My favorite color is blue.", interaction_id="pref_01", scope=scope)
    ctx1 = memory_client.retrieve_context("What is my favorite color?", scope=scope)
    assert any(m.claim.object_ == "blue" for m in ctx1.memories)

    # Step 2: Update preference
    memory_client.ingest("My favorite color is green.", interaction_id="pref_02", scope=scope)
    ctx2 = memory_client.retrieve_context("What is my favorite color?", scope=scope)

    active_colors = [m.claim.object_ for m in ctx2.memories]
    assert "green" in active_colors
    assert "blue" not in active_colors, "Stale memory 'blue' was retrieved as active!"

    # Verify revision lineage
    all_facts = memory_client.service.get_all_facts(scope=scope)
    old_fact = next(f for f in all_facts if f.object_ == "blue")
    assert old_fact.status == ClaimStatus.SUPERSEDED
    assert old_fact.superseded_by is not None


def test_temporal_disambiguation(memory_client):
    """Benchmark: Historical facts with explicit temporal intervals do not conflict with current facts."""
    scope = Scope(tenant_id="benchmark", user_id="user_gamma")
    repo = memory_client.repository

    # Fact 1: Historical residency in 2020
    past_fact = Fact(
        scope=scope,
        subject="User",
        predicate="lives in",
        object_="Austin",
        valid_time=TemporalInterval(
            valid_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
            valid_to=datetime(2020, 12, 31, tzinfo=timezone.utc),
        ),
        metadata=FactMetadata(source_interaction_id="hist_01"),
    )
    # Fact 2: Current residency in 2026
    current_fact = Fact(
        scope=scope,
        subject="User",
        predicate="lives in",
        object_="New York",
        valid_time=TemporalInterval(
            valid_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
            valid_to=None,
        ),
        metadata=FactMetadata(source_interaction_id="curr_01"),
    )

    memory_client.service.resolver.resolve_and_store([past_fact, current_fact])

    # Check temporal query at historical point in 2020
    past_query_time = datetime(2020, 6, 15, tzinfo=timezone.utc)
    historical_valid = repo.get_active_claims_at(past_query_time, scope=scope)
    valid_cities = [f.object_ for f in historical_valid]
    assert "Austin" in valid_cities
    assert "New York" not in valid_cities

    # Check temporal query at current point in 2026
    current_query_time = datetime(2026, 6, 15, tzinfo=timezone.utc)
    current_valid = repo.get_active_claims_at(current_query_time, scope=scope)
    valid_cities_now = [f.object_ for f in current_valid]
    assert "New York" in valid_cities_now
    assert "Austin" not in valid_cities_now


def test_explicit_denial_and_retraction(memory_client):
    """Benchmark: Explicit user denial transitions claim to RETRACTED; subsequent queries abstain."""
    scope = Scope(tenant_id="benchmark", user_id="user_delta")
    memory_client.ingest("I like mushrooms.", interaction_id="turn_like", scope=scope)

    all_facts = memory_client.service.get_all_facts(scope=scope)
    mushroom_fact = next(f for f in all_facts if f.object_ == "mushrooms")

    # Retract the assertion
    retract_res = memory_client.retract(mushroom_fact.id)
    assert retract_res.success is True
    assert retract_res.claim.status == ClaimStatus.RETRACTED

    # Querying should now abstain or return no active matches
    query_res = memory_client.retrieve_context("Do I like mushrooms?", scope=scope)
    active_mushrooms = [m for m in query_res.memories if m.claim.status == ClaimStatus.ACTIVE]
    assert len(active_mushrooms) == 0


def test_multitenant_scope_isolation(memory_client):
    """Benchmark: Strict isolation prevents cross-tenant or cross-user memory leakage."""
    scope_tenant_a = Scope(tenant_id="tenant_A", user_id="user_1")
    scope_tenant_b = Scope(tenant_id="tenant_B", user_id="user_1")

    # Ingest secret for tenant A
    memory_client.ingest("My favorite food is sushi.", interaction_id="sec_01", scope=scope_tenant_a)

    # Query from tenant B
    tenant_b_results = memory_client.retrieve("favorite food", scope=scope_tenant_b)
    assert len(tenant_b_results) == 0, "Data leaked from tenant A to tenant B!"

    # Query from tenant A
    tenant_a_results = memory_client.retrieve("favorite food", scope=scope_tenant_a)
    assert len(tenant_a_results) >= 1
    assert tenant_a_results[0].object_ == "sushi"


def test_verified_gdpr_purge_compliance(memory_client):
    """Benchmark: GDPR purge wipes user memory and invalidates active retrieval."""
    scope = Scope(tenant_id="gdpr_corp", user_id="user_eu")
    memory_client.ingest("I live in Berlin.", interaction_id="turn_eu_1", scope=scope)
    memory_client.ingest("I prefer coffee.", interaction_id="turn_eu_2", scope=scope)

    health_before = memory_client.health(scope=scope)
    assert health_before["active_facts"] == 2

    # Execute purge for User in this scope
    purge_result = memory_client.purge("User", scope=scope)
    assert purge_result["status"] == "SUCCESS"
    assert purge_result["purged_count"] == 2

    health_after = memory_client.health(scope=scope)
    assert health_after["active_facts"] == 0
    assert health_after["forgotten_facts"] == 2

    # Retrieval must abstain
    query_res = memory_client.retrieve_context("Where do I live in Berlin?", scope=scope)
    assert query_res.status == RetrievalStatus.ABSTAIN
    assert len(query_res.memories) == 0


def test_bi_temporal_boston_chicago_query_modes(memory_client):
    """
    Benchmark P0-A & P0-B: Current vs historical validity queries.
    'I lived in Boston in 2020' + 'I live in Chicago' (2026).
    """
    scope = Scope(tenant_id="benchmark", user_id="user_bitemporal")
    from app.memory.domain import QueryMode

    # Ingest historical residence and current residence
    memory_client.ingest("I lived in Boston in 2020.", interaction_id="turn_bost", scope=scope)
    memory_client.ingest("I live in Chicago in 2026.", interaction_id="turn_chi", scope=scope)

    # 1. CURRENT query -> returns Chicago
    curr_results = memory_client.retrieve("Where do I live?", scope=scope, mode=QueryMode.CURRENT)
    curr_cities = [f.object_ for f in curr_results]
    assert "Chicago" in curr_cities

    # 2. AS_OF_VALID_TIME (2020) -> returns Boston
    time_2020 = datetime(2020, 6, 1, tzinfo=timezone.utc)
    hist_2020_res = memory_client.retrieve(
        "Where do I live?", scope=scope, mode=QueryMode.AS_OF_VALID_TIME, target_time=time_2020
    )
    hist_2020_cities = [f.object_ for f in hist_2020_res]
    assert "Boston" in hist_2020_cities
    assert "Chicago" not in hist_2020_cities

    # 3. HISTORY query -> returns both
    history_res = memory_client.retrieve("Where do I live?", scope=scope, mode=QueryMode.HISTORY)
    hist_cities = [f.object_ for f in history_res]
    assert "Boston" in hist_cities
    assert "Chicago" in hist_cities


def test_multi_valued_preferences_coexistence(memory_client):
    """
    Benchmark P0-C: Multi-valued properties (e.g. preferences/likes) coexist without false supersession.
    """
    scope = Scope(tenant_id="benchmark", user_id="user_poly")
    memory_client.ingest("I prefer Python.", interaction_id="turn_py", scope=scope)
    memory_client.ingest("I also like Rust.", interaction_id="turn_rs", scope=scope)

    active_facts = memory_client.service.get_all_facts(scope=scope)
    active_objects = [f.object_ for f in active_facts if f.status == ClaimStatus.ACTIVE]
    assert "Python" in active_objects
    assert "Rust" in active_objects


def test_plan_modality_does_not_overwrite_current_city(memory_client):
    """
    Benchmark P0-C & P2-G: Plan/hypothetical assertions ('might move to London')
    must NOT overwrite current factual state ('live in Chicago').
    """
    scope = Scope(tenant_id="benchmark", user_id="user_modal")
    from app.memory.domain import ClaimModality

    memory_client.ingest("I live in Chicago.", interaction_id="turn_city", scope=scope)
    memory_client.ingest("I might move to London.", interaction_id="turn_plan", scope=scope)

    all_facts = memory_client.service.get_all_facts(scope=scope)
    active_facts = [f for f in all_facts if f.status == ClaimStatus.ACTIVE]

    # Current residence is still Chicago
    residence = next(f for f in active_facts if f.predicate == "lives in")
    assert residence.object_ == "Chicago"
    assert residence.modality == ClaimModality.FACT

    # Plan is stored separately
    plan = next(f for f in active_facts if f.predicate == "plans to move to")
    assert plan.object_ == "London"
    assert plan.modality == ClaimModality.PLAN


def test_negative_preference_is_not_destructive_retraction(memory_client):
    """
    Benchmark P0-D: Negative preference ('I don't like mushrooms') is recorded as
    an active negative preference, not an unguided deletion/retraction.
    """
    scope = Scope(tenant_id="benchmark", user_id="user_dislike")
    from app.memory.domain import ClaimModality

    memory_client.ingest("I live in Boston.", interaction_id="turn_bost", scope=scope)
    memory_client.ingest("I don't like mushrooms.", interaction_id="turn_dislike", scope=scope)

    all_facts = memory_client.service.get_all_facts(scope=scope)
    active_facts = [f for f in all_facts if f.status == ClaimStatus.ACTIVE]

    # City remains untouched
    assert any(f.object_ == "Boston" for f in active_facts)

    # Negative preference is stored
    dislike = next(f for f in active_facts if f.object_ == "mushrooms")
    assert dislike.predicate == "dislikes"
    assert dislike.modality == ClaimModality.PREFERENCE
    assert dislike.status == ClaimStatus.ACTIVE


def test_audit_tombstone_cryptographic_verification(memory_client):
    """
    Benchmark P1-F: Verifiable purge creates non-PII audit tombstones,
    deletes raw evidence, and redacts personal content.
    """
    scope = Scope(tenant_id="benchmark", user_id="user_tombstone")
    memory_client.ingest("I live in Zurich.", interaction_id="turn_zh", scope=scope)

    purge_res = memory_client.purge("User", scope=scope)
    assert purge_res["status"] == "SUCCESS"
    assert purge_res["purged_count"] == 1
    assert "receipt" in purge_res
    receipt = purge_res["receipt"]
    assert receipt["audit_tombstones_created"] == 1
    assert receipt["evidence_spans_deleted"] is True

    # Check tombstones in SQLite
    conn = memory_client.repository._conn
    cursor = conn.cursor()
    cursor.execute("SELECT claim_id, purged_at, audit_hash, content_cleared FROM audit_tombstones")
    tombstones = cursor.fetchall()
    assert len(tombstones) == 1
    tomb = tombstones[0]
    assert tomb[3] == 1  # content_cleared
    assert len(tomb[2]) == 64  # SHA256 hex digest length

    # Check that personal content in facts is permanently redacted
    cursor.execute("SELECT subject, object FROM facts WHERE status = 'forgotten'")
    forgotten_row = cursor.fetchone()
    assert forgotten_row[0] == "[REDACTED]"
    assert forgotten_row[1] == "[REDACTED]"



def test_adk_memory_service_adapter(memory_client):
    """
    Benchmark P3-I: ADK BaseMemoryService adapter interoperates seamlessly with RecallLedger.
    """
    from app.memory.adapters.adk_adapter import RecallLedgerADKMemoryService
    from google.adk.memory.base_memory_service import SearchMemoryResponse

    adk_service = RecallLedgerADKMemoryService(memory_client.service)
    memory_client.ingest("I live in San Francisco.", interaction_id="turn_sf", scope=Scope(tenant_id="adk_app", user_id="user_adk"))

    response = adk_service.search_memory(app_name="adk_app", user_id="user_adk", query="Where do I live?")
    assert isinstance(response, SearchMemoryResponse)
    assert len(response.memories) >= 1
    first_mem = response.memories[0]
    assert "San Francisco" in first_mem.content.parts[0].text
    assert first_mem.custom_metadata["status"] == "active"

