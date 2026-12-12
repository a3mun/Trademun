import pytest

from api.paper_worker import worker_enabled, main


@pytest.mark.parametrize("value", ["1", "true", "YES", "on", " True "])
def test_paper_worker_requires_explicit_true_opt_in(value):
    assert worker_enabled(value) is True


@pytest.mark.parametrize("value", [None, "", "0", "false", "off", "enabled"])
def test_paper_worker_is_disabled_by_default(value, monkeypatch):
    if value is None:
        monkeypatch.delenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", raising=False)
        assert worker_enabled() is False
    else:
        assert worker_enabled(value) is False


def test_paper_worker_main_exits_before_database_init_when_disabled(monkeypatch):
    monkeypatch.delenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", raising=False)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
