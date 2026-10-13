import pytest
from app.agent import recall_memory, store_memory, memory_service
from app.memory.domain import FactStatus


@pytest.fixture(autouse=True)
def clean_memory():
    memory_service.purge_user_memory(subject="User")
    yield
    memory_service.purge_user_memory(subject="User")


def test_agent_memory_flow():
    # 1. Initially recall should return no relevant memories
    res = recall_memory("Where do I live?")
    assert "No relevant active memories found" in res

    # 2. Store initial fact
    store_res = store_memory("I live in Boston.")
    assert "Recorded 'User lives in Boston'" in store_res

    # 3. Query recall memory
    recall_res = recall_memory("Where do I live in Boston?")
    assert "User lives in Boston" in recall_res

    # 4. Update/correct fact
    update_res = store_memory("I moved to Chicago.")
    assert "superseded" in update_res
    assert "Chicago" in update_res

    # 5. Query recall memory again: should contain Chicago, but NOT Boston
    recall_res_after = recall_memory("Where do I live in Chicago?")
    assert "User lives in Chicago" in recall_res_after
    
    # Confirm Boston is superseded and not retrieved as active
    all_active = memory_service.get_all_facts(FactStatus.ACTIVE)
    active_objects = [f.object_ for f in all_active]
    assert "Chicago" in active_objects
    assert "Boston" not in active_objects
