import pytest
from datetime import datetime, timezone

from app.memory.domain import Fact, FactMetadata, FactStatus
from app.memory.adapters.sqlite_repository import SQLiteMemoryRepository


@pytest.fixture
def repository():
    return SQLiteMemoryRepository(db_path=":memory:")


def test_save_and_get_fact(repository):
    metadata = FactMetadata(source_interaction_id="turn_1", extraction_confidence=0.9)
    fact = Fact(
        subject="User",
        predicate="lives in",
        object_="New York",
        metadata=metadata
    )
    
    repository.save(fact)
    retrieved_fact = repository.get_by_id(fact.id)
    
    assert retrieved_fact is not None
    assert retrieved_fact.id == fact.id
    assert retrieved_fact.subject == "User"
    assert retrieved_fact.status == FactStatus.ACTIVE
    assert retrieved_fact.metadata.source_interaction_id == "turn_1"


def test_update_and_supersede_fact(repository):
    # 1. Save original fact
    metadata = FactMetadata(source_interaction_id="turn_1", extraction_confidence=0.9)
    original_fact = Fact(
        subject="User",
        predicate="lives in",
        object_="New York",
        metadata=metadata
    )
    repository.save(original_fact)
    
    # 2. Create new fact that supersedes the original
    new_metadata = FactMetadata(source_interaction_id="turn_2", extraction_confidence=0.95)
    new_fact = Fact(
        subject="User",
        predicate="lives in",
        object_="San Francisco",
        metadata=new_metadata
    )
    repository.save(new_fact)
    
    # 3. Update original fact to be superseded
    superseded_fact = original_fact.supersede(new_fact.id)
    repository.update(superseded_fact)
    
    # Assertions
    retrieved_original = repository.get_by_id(original_fact.id)
    assert retrieved_original.status == FactStatus.SUPERSEDED
    assert retrieved_original.superseded_by == new_fact.id
    
    retrieved_new = repository.get_by_id(new_fact.id)
    assert retrieved_new.status == FactStatus.ACTIVE
    
    # Test get_all_by_status
    active_facts = repository.get_all_by_status(FactStatus.ACTIVE)
    assert len(active_facts) == 1
    assert active_facts[0].id == new_fact.id
    
    superseded_facts = repository.get_all_by_status(FactStatus.SUPERSEDED)
    assert len(superseded_facts) == 1
    assert superseded_facts[0].id == original_fact.id


def test_get_history(repository):
    # Fact 1
    fact1 = Fact(
        subject="User", predicate="likes", object_="Apples",
        metadata=FactMetadata(source_interaction_id="1", extraction_confidence=1.0)
    )
    repository.save(fact1)
    
    # Fact 2 supersedes Fact 1
    fact2 = Fact(
        subject="User", predicate="likes", object_="Bananas",
        metadata=FactMetadata(source_interaction_id="2", extraction_confidence=1.0)
    )
    repository.save(fact2)
    repository.update(fact1.supersede(fact2.id))
    
    # Fact 3 supersedes Fact 2
    fact3 = Fact(
        subject="User", predicate="likes", object_="Cherries",
        metadata=FactMetadata(source_interaction_id="3", extraction_confidence=1.0)
    )
    repository.save(fact3)
    repository.update(fact2.supersede(fact3.id))
    
    history = repository.get_history(fact1.id)
    assert len(history) == 3
    assert history[0].id == fact1.id
    assert history[1].id == fact2.id
    assert history[2].id == fact3.id
