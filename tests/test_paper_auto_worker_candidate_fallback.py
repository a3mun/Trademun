from __future__ import annotations

import ast
from pathlib import Path

AUTO_WORKER_PATH = Path(__file__).resolve().parent.parent / "services" / "trading_bot_paper_auto_worker.py"
PAPER_WORKER_PATH = Path(__file__).resolve().parent.parent / "api" / "paper_worker.py"
SCHEDULER_WORKER_PATH = Path(__file__).resolve().parent.parent / "api" / "scheduler_worker.py"


def _load_candidate_specific_blocks() -> set[str]:
    tree = ast.parse(AUTO_WORKER_PATH.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "candidate_specific_blocks":
                    return set(ast.literal_eval(node.value))
    raise AssertionError("candidate_specific_blocks not found in trading_bot_paper_auto_worker.py")


def _load_max_analysis_attempts() -> int:
    tree = ast.parse(AUTO_WORKER_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "_MAX_ANALYSIS_ATTEMPTS_PER_CYCLE":
                    return int(ast.literal_eval(node.value))
    raise AssertionError("_MAX_ANALYSIS_ATTEMPTS_PER_CYCLE not found in trading_bot_paper_auto_worker.py")


def _simulate_candidate_loop(candidates: list[dict], outcomes: dict[str, object], blocks: set[str], cap: int) -> tuple[list[str], str]:
    tried: list[str] = []
    for candidate in candidates[:cap]:
        symbol = str(candidate["market_symbol"])
        tried.append(symbol)
        result = outcomes[symbol]
        if isinstance(result, str):
            reason_code = result.split(":", 1)[0]
            if reason_code in blocks:
                continue
            return tried, f"blocked_fatal:{reason_code}"
        if result.get("duplicate"):
            return tried, "duplicate"
        if result.get("created"):
            return tried, "created"
    return tried, "exhausted"


def test_auto_worker_uses_cycle_resource_guard_not_top_3_cap() -> None:
    source = AUTO_WORKER_PATH.read_text(encoding="utf-8")
    assert "for candidate in candidates[:3]:" not in source
    assert "for candidate in candidates[:_MAX_ANALYSIS_ATTEMPTS_PER_CYCLE]:" in source
    assert _load_max_analysis_attempts() == 60


def test_candidate_4_is_reached_when_first_3_hit_candidate_specific_blocks() -> None:
    blocks = _load_candidate_specific_blocks()
    cap = _load_max_analysis_attempts()
    assert "paper_market_closed_weekend" in blocks
    assert "paper_position_already_open" in blocks
    assert "paper_tp_ladder_net_reward_not_positive" in blocks

    candidates = [{"market_symbol": f"SYM{i}USDT"} for i in range(1, 6)]
    outcomes = {
        "SYM1USDT": "paper_market_closed_weekend:closed",
        "SYM2USDT": "paper_position_already_open:dup",
        "SYM3USDT": "paper_tp_ladder_net_reward_not_positive:fees",
        "SYM4USDT": {"created": True},
        "SYM5USDT": {"created": True},
    }
    tried, status = _simulate_candidate_loop(candidates, outcomes, blocks, cap)
    assert tried == ["SYM1USDT", "SYM2USDT", "SYM3USDT", "SYM4USDT"]
    assert status == "created"


def test_candidate_loop_stops_immediately_on_duplicate_or_fatal_session_block() -> None:
    blocks = _load_candidate_specific_blocks()
    cap = _load_max_analysis_attempts()
    candidates = [{"market_symbol": f"SYM{i}USDT"} for i in range(1, 5)]

    tried_dup, status_dup = _simulate_candidate_loop(
        candidates,
        {"SYM1USDT": {"duplicate": True}, "SYM2USDT": {"created": True}},
        blocks,
        cap,
    )
    assert tried_dup == ["SYM1USDT"]
    assert status_dup == "duplicate"

    tried_fatal, status_fatal = _simulate_candidate_loop(
        candidates,
        {"SYM1USDT": "paper_daily_loss_limit_reached", "SYM2USDT": {"created": True}},
        blocks,
        cap,
    )
    assert tried_fatal == ["SYM1USDT"]
    assert status_fatal == "blocked_fatal:paper_daily_loss_limit_reached"


def test_paper_worker_and_scheduler_worker_quote_exit_caps_match() -> None:
    paper_source = PAPER_WORKER_PATH.read_text(encoding="utf-8")
    scheduler_source = SCHEDULER_WORKER_PATH.read_text(encoding="utf-8")
    assert "max_positions_per_session=50" in paper_source
    assert "max_positions_per_session=10," not in paper_source
    assert "max_positions_per_session=50" in scheduler_source
