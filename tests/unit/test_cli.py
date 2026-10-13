import json
import os
import subprocess
import sys
import tempfile
import pytest


def run_cli(*args):
    cmd = [sys.executable, "-m", "recallledger.cli", *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode, res.stdout, res.stderr


def test_cli_help():
    code, stdout, stderr = run_cli("--help")
    assert code == 0
    assert "RecallLedger" in stdout
    assert "init" in stdout
    assert "doctor" in stdout
    assert "purge" in stdout


def test_cli_init_and_doctor():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "cli_test.db")
        code, stdout, _ = run_cli("init", "--db", db_path)
        assert code == 0
        assert "Initialized RecallLedger database" in stdout

        # Doctor text
        code, stdout, _ = run_cli("doctor", "--db", db_path)
        assert code == 0
        assert "Status:          HEALTHY" in stdout
        assert "Schema Version:  1" in stdout

        # Doctor json
        code, stdout, _ = run_cli("doctor", "--db", db_path, "--json")
        assert code == 0
        data = json.loads(stdout)
        assert data["schema_version"] == 1
        assert data["status"] == "HEALTHY"


def test_cli_add_and_search():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "cli_test2.db")
        # Add turn
        code, stdout, _ = run_cli("add", "--text", "I prefer dark roast coffee", "--user", "user_c", "--db", db_path)
        assert code == 0
        assert "User prefers dark roast coffee" in stdout

        # Search matching
        code, stdout, _ = run_cli("search", "--query", "coffee", "--user", "user_c", "--db", db_path)
        assert code == 0
        assert "SUFFICIENT" in stdout
        assert "dark roast coffee" in stdout

        # Search json
        code, stdout, _ = run_cli("search", "--query", "coffee", "--user", "user_c", "--db", db_path, "--json")
        assert code == 0
        data = json.loads(stdout)
        assert data["status"] == "sufficient"
        assert len(data["memories"]) == 1


def test_cli_inspect_and_history():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "cli_test3.db")
        run_cli("add", "--text", "I live in Boston.", "--user", "user_d", "--db", db_path)
        _, stdout, _ = run_cli("search", "--query", "live", "--user", "user_d", "--db", db_path, "--json")
        data = json.loads(stdout)
        claim_id = data["memories"][0]["claim"]["id"]

        # Inspect
        code, stdout, _ = run_cli("inspect", claim_id, "--db", db_path)
        assert code == 0
        assert "Memory Claim Inspection:" in stdout
        assert "Boston" in stdout

        # Inspect JSON
        code, stdout, _ = run_cli("inspect", claim_id, "--db", db_path, "--json")
        assert code == 0
        insp_data = json.loads(stdout)
        assert insp_data["claim"]["object_"] == "Boston"

        # Update and history
        run_cli("add", "--text", "I moved to Chicago.", "--user", "user_d", "--db", db_path)
        code, stdout, _ = run_cli("history", claim_id, "--db", db_path)
        assert code == 0
        assert "Revision History" in stdout


def test_cli_purge_confirmation_safeguard():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "cli_test4.db")
        run_cli("add", "--text", "Secret info", "--user", "user_e", "--db", db_path)

        # Without --yes in subprocess (non-interactive): must fail safely
        code, stdout, stderr = run_cli("purge", "--user", "user_e", "--db", db_path)
        assert code == 1
        assert "Destructive action" in stderr

        # With --yes flag: must succeed
        code, stdout, _ = run_cli("purge", "--user", "user_e", "--db", db_path, "--yes")
        assert code == 0
        assert "Purge Verification Receipt" in stdout
        assert "SUCCESS" in stdout
