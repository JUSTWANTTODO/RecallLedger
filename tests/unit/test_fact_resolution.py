import pytest
from app.memory.adapters.sqlite_repository import SQLiteMemoryRepository
from app.memory.domain import FactStatus
from app.memory.extractor import RuleBasedFactExtractor
from app.memory.resolver import FactResolver


@pytest.fixture
def repository():
    return SQLiteMemoryRepository(db_path=":memory:")


@pytest.fixture
def extractor():
    return RuleBasedFactExtractor()


@pytest.fixture
def resolver(repository):
    return FactResolver(repository=repository)


def test_extract_and_resolve_single_turn(extractor, resolver, repository):
    text = "I live in Seattle."
    facts = extractor.extract_facts(text, interaction_id="turn_1")
    assert len(facts) == 1
    assert facts[0].subject == "User"
    assert facts[0].predicate == "lives in"
    assert facts[0].object_ == "Seattle"

    results = resolver.resolve_and_store(facts)
    assert len(results) == 1
    stored_fact, superseded_ids = results[0]
    assert len(superseded_ids) == 0

    active_facts = repository.get_all_by_status(FactStatus.ACTIVE)
    assert len(active_facts) == 1
    assert active_facts[0].object_ == "Seattle"


def test_contradiction_resolution_multi_turn(extractor, resolver, repository):
    # Turn 1: User lives in Seattle
    facts_turn_1 = extractor.extract_facts("I live in Seattle.", interaction_id="turn_1")
    resolver.resolve_and_store(facts_turn_1)

    # Verify initial state
    active_facts = repository.get_all_by_status(FactStatus.ACTIVE)
    assert len(active_facts) == 1
    initial_fact_id = active_facts[0].id

    # Turn 2: User moved to San Francisco (contradiction / correction)
    facts_turn_2 = extractor.extract_facts("I moved to San Francisco.", interaction_id="turn_2")
    assert len(facts_turn_2) == 1
    assert facts_turn_2[0].object_ == "San Francisco"

    results = resolver.resolve_and_store(facts_turn_2)
    assert len(results) == 1
    new_fact, superseded_ids = results[0]
    assert initial_fact_id in superseded_ids

    # Check repository state
    active = repository.get_all_by_status(FactStatus.ACTIVE)
    assert len(active) == 1
    assert active[0].object_ == "San Francisco"

    superseded = repository.get_all_by_status(FactStatus.SUPERSEDED)
    assert len(superseded) == 1
    assert superseded[0].id == initial_fact_id
    assert superseded[0].superseded_by == new_fact.id

    # Check history chain
    history = repository.get_history(initial_fact_id)
    assert len(history) == 2
    assert history[0].object_ == "Seattle"
    assert history[1].object_ == "San Francisco"
