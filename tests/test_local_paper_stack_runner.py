from __future__ import annotations

from pathlib import Path

import pytest

from scripts.run_local_paper_stack import (
    build_child_environment,
    validate_database_url,
)


def test_local_paper_runner_defaults_are_safe_and_shared():
    env = build_child_environment(
        "sqlite:///./data/trading_bot_local_qa.db",
        {"KEEP_EXISTING": "yes", "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED": "true"},
    )

    assert env["DATABASE_URL"] == "sqlite:///./data/trading_bot_local_qa.db"
    assert env["TRADING_BOT_PAPER_POSITION_WORKER_ENABLED"] == "true"
    assert env["TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED"] == "false"
    assert env["TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED"] == "false"
    assert env["SCHEDULER_ENABLED"] == "false"
    assert env["DISABLE_NOTIFICATIONS"] == "true"
    assert env["KEEP_EXISTING"] == "yes"


def test_local_paper_runner_rejects_primary_database(tmp_path: Path):
    with pytest.raises(ValueError, match="refusing_primary_database"):
        validate_database_url("sqlite:///./data/trademun.db", root=tmp_path)


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql://localhost/trademun",
        "sqlite:///:memory:",
        "sqlite:///",
    ],
)
def test_local_paper_runner_rejects_non_file_sqlite_targets(tmp_path: Path, database_url: str):
    with pytest.raises(ValueError):
        validate_database_url(database_url, root=tmp_path)


def test_local_paper_runner_accepts_isolated_qa_database(tmp_path: Path):
    result = validate_database_url(
        "sqlite:///./data/trading_bot_local_qa.db",
        root=tmp_path,
    )

    assert result == (tmp_path / "data" / "trading_bot_local_qa.db").resolve()
