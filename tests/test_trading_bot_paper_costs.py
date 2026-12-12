import pytest

from services.trading_bot_paper_costs import (
    PaperExecutionCostError,
    validate_paper_execution_costs,
)


def test_paper_execution_costs_are_normalized_as_user_estimates_only():
    result = validate_paper_execution_costs(
        fee_rate="0.001", exit_slippage_rate="0.0005"
    )
    assert result["fee_rate"] == "0.001"
    assert result["exit_slippage_rate"] == "0.0005"
    assert result["renewal_fee_per_candle"] == "0"
    assert result["cost_source"] == "user_estimate"
    assert result["execution_authorized"] is False


@pytest.mark.parametrize(
    ("fee", "slippage"),
    [
        ("NaN", "0"),
        ("Infinity", "0"),
        ("-0.1", "0"),
        ("0.1001", "0"),
        ("0.001", "0.0501"),
        ("0", "-0.001"),
    ],
)
def test_invalid_paper_execution_cost_assumptions_are_rejected(fee, slippage):
    with pytest.raises(PaperExecutionCostError):
        validate_paper_execution_costs(
            fee_rate=fee, exit_slippage_rate=slippage
        )

def test_paper_execution_costs_accept_documented_ui_upper_bounds():
    costs = validate_paper_execution_costs(
        fee_rate="0.1",
        exit_slippage_rate="0.05",
    )
    assert costs["fee_rate"] == "0.1"
    assert costs["exit_slippage_rate"] == "0.05"
