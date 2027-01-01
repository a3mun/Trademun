from __future__ import annotations

from pathlib import Path

PANEL_PATH = (
    Path(__file__).resolve().parent.parent
    / "frontend"
    / "src"
    / "components"
    / "trading-bot"
    / "TradingBotPanel.tsx"
)


def _format_closed_position_reason_py(
    close_reason: str | None,
    *,
    take_profit_progress: list[dict] | None = None,
    breakeven_activated: bool = False,
) -> str:
    if close_reason == "take_profit":
        return "حد سود"
    if close_reason == "manual_close":
        return "بستن دستی"
    if close_reason == "expired":
        return "پایان مهلت"
    if close_reason == "stop_loss":
        progress = take_profit_progress or []
        hit_indexes = [
            tp["index"]
            for tp in progress
            if tp.get("status") in {"complete", "partial"}
            and isinstance(tp.get("index"), int)
            and tp["index"] > 0
        ]
        if hit_indexes:
            return f"حد ضرر TP{max(hit_indexes)}"
        if breakeven_activated:
            return "حد ضرر TP1"
        return "حد ضرر"
    return "نامشخص"


def test_panel_uses_shared_format_closed_position_reason_helper() -> None:
    source = PANEL_PATH.read_text(encoding="utf-8")
    assert "export function formatClosedPositionReason(" in source
    assert "return `حد ضرر TP${Math.max(...hitIndexes)}`;" in source
    assert source.count("{formatClosedPositionReason(item)}") == 2
    assert 'data-bot-section="setup-cards" className="grid grid-cols-1 items-stretch gap-2 lg:grid-cols-2"' in source
    assert "mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2" in source


def test_closed_position_reason_labels_for_sl_and_post_tp_exits() -> None:
    # Normal SL without TP hit stays "حد ضرر"
    assert _format_closed_position_reason_py("stop_loss") == "حد ضرر"
    assert (
        _format_closed_position_reason_py(
            "stop_loss",
            take_profit_progress=[{"index": 1, "status": "pending"}],
        )
        == "حد ضرر"
    )
    # SL after TP1 hit (complete or partial) -> "حد ضرر TP1"
    assert (
        _format_closed_position_reason_py(
            "stop_loss",
            take_profit_progress=[
                {"index": 1, "status": "complete"},
                {"index": 2, "status": "pending"},
            ],
            breakeven_activated=True,
        )
        == "حد ضرر TP1"
    )
    assert (
        _format_closed_position_reason_py(
            "stop_loss",
            take_profit_progress=[{"index": 1, "status": "partial"}],
        )
        == "حد ضرر TP1"
    )
    # SL after TP2 hit -> "حد ضرر TP2"
    assert (
        _format_closed_position_reason_py(
            "stop_loss",
            take_profit_progress=[
                {"index": 1, "status": "complete"},
                {"index": 2, "status": "complete"},
                {"index": 3, "status": "pending"},
            ],
            breakeven_activated=True,
        )
        == "حد ضرر TP2"
    )
    # Legacy breakeven row without take_profit_progress -> "حد ضرر TP1"
    assert (
        _format_closed_position_reason_py("stop_loss", breakeven_activated=True)
        == "حد ضرر TP1"
    )
    # Non-SL reasons remain intact
    assert _format_closed_position_reason_py("take_profit") == "حد سود"
    assert _format_closed_position_reason_py("manual_close") == "بستن دستی"
    assert _format_closed_position_reason_py("expired") == "پایان مهلت"
