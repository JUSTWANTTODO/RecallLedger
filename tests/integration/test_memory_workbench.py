import pytest
from fastapi.testclient import TestClient
from app.fast_api_app import app
from app.agent import memory_service
from app.memory.domain import Fact, FactMetadata, FactStatus


@pytest.fixture
def client():
    # Use TestClient with lifespan context or without depending on need
    return TestClient(app)


def test_list_facts_endpoint(client):
    # Setup some facts in memory_service
    memory_service.record_interaction("I live in Denver.", interaction_id="test_api_1")
    
    response = client.get("/memory/facts")
    assert response.status_code == 200
    facts = response.json()
    assert len(facts) >= 1
    assert any(f["object_"] == "Denver" for f in facts)


def test_history_endpoint(client):
    # Create fact 1 on single-valued property
    memory_service.record_interaction("I live in Austin.", interaction_id="res_1")
    all_facts = memory_service.get_all_facts(FactStatus.ACTIVE)
    initial_fact = next(f for f in all_facts if f.object_ == "Austin")
    
    # Supersede with fact 2
    memory_service.record_interaction("I moved to Boulder.", interaction_id="res_2")
    
    # Query history of the initial fact
    response = client.get(f"/memory/facts/{initial_fact.id}/history")
    assert response.status_code == 200
    history = response.json()
    assert len(history) == 2
    assert history[0]["object_"] == "Austin"
    assert history[0]["status"] == "superseded"
    assert history[1]["object_"] == "Boulder"
    assert history[1]["status"] == "active"

