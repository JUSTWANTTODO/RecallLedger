import os
import tempfile
import pytest

from recallledger import (
    RecallLedger,
    RecallLedgerClient,
    Scope,
    Fact,
    FactStatus,
    ClaimModality,
    QueryMode,
    RetrievalStatus,
)


def test_public_api_imports():
    assert RecallLedger is not None
    assert RecallLedgerClient is not None
    assert Scope is not None
    assert Fact is not None
    assert QueryMode.CURRENT == "current"


def test_public_api_context_manager():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "api_test.db")
        with RecallLedger(db_path=db_path) as ledger:
            msg = ledger.add(text="I live in Seattle.", user_id="u1")
            assert "User lives in Seattle" in msg
            active = ledger.retrieve("Where do I live?", user_id="u1")
            assert len(active) == 1
            assert active[0].object_ == "Seattle"


def test_public_api_abstention():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "api_test_abstain.db")
        with RecallLedger(db_path=db_path) as ledger:
            ledger.add(text="I work at TechCorp.", user_id="u2")
            res = ledger.retrieve_context("What is my favorite sport?", user_id="u2")
            assert res.status == RetrievalStatus.ABSTAIN
            assert len(res.memories) == 0


def test_public_api_inspect_and_history():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "api_test_inspect.db")
        with RecallLedger(db_path=db_path) as ledger:
            ledger.add(text="I live in Austin.", user_id="u3")
            active = ledger.retrieve("Where do I live?", user_id="u3")
            assert len(active) == 1
            claim_id = active[0].id

            insp = ledger.inspect(claim_id)
            assert insp is not None
            assert insp.claim.id == claim_id
            assert len(insp.evidence) >= 1
            assert "Austin" in insp.evidence[0].content

            # Correct
            ledger.add(text="I moved to Denver.", user_id="u3")
            history = ledger.history(claim_id)
            assert len(history) >= 2


def test_public_api_export_and_purge():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "api_test_purge.db")
        with RecallLedger(db_path=db_path) as ledger:
            ledger.add(text="I like green tea.", user_id="u4")
            export_data = ledger.export(user_id="u4")
            assert export_data["total_claims"] == 1
            assert export_data["claims"][0]["object_"] == "green tea"

            purge_res = ledger.purge(user_id="u4")
            assert purge_res["status"] == "SUCCESS"
            assert purge_res["purged_count"] == 1

            # After purge, current retrieval returns nothing
            active_after = ledger.retrieve("tea", user_id="u4")
            assert len(active_after) == 0
