import pytest

from api.paper_worker import worker_enabled, main


@pytest.mark.parametrize("value", ["1", "true", "YES", "on", " True "])
def test_paper_worker_requires_explicit_true_opt_in(value):
    assert worker_enabled(value) is True


@pytest.mark.parametrize("value", [None, "", "0", "false", "off", "enabled"])
def test_paper_worker_is_disabled_by_default(value, monkeypatch):
    if value is None:
        monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "false")
        assert worker_enabled() is False
    else:
        assert worker_enabled(value) is False


def test_paper_worker_main_exits_before_database_init_when_disabled(monkeypatch):
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "false")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2

def test_auto_entry_worker_requires_position_manager(monkeypatch):
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "false")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_standalone_worker_registers_both_opt_in_jobs(monkeypatch):
    import api.database as database
    import api.paper_worker as worker

    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "true")
    monkeypatch.setattr(database, "init_db", lambda: None)
    from core import nobitex_ws
    ws_started = []
    class FakeWsThread:
        def is_alive(self):
            return True

    def start_ws():
        ws_started.append(True)
        return FakeWsThread()

    monkeypatch.setattr(
        nobitex_ws, "start_nobitex_ws_background_thread", start_ws,
    )
    captured = {}

    class FakeScheduler:
        def __init__(self, **kwargs):
            captured["timezone"] = kwargs.get("timezone")
            captured["jobs"] = []

        def add_job(self, func, trigger, **kwargs):
            captured["jobs"].append(kwargs["id"])

        def start(self):
            captured["started"] = True

    monkeypatch.setattr(worker, "BlockingScheduler", FakeScheduler)
    main()
    assert captured["timezone"] == "UTC"
    assert captured["started"] is True
    assert ws_started == [True]
    assert captured["jobs"] == [
        "trading_bot_paper_position_manager",
        "trading_bot_paper_quote_exit_manager",
        "trading_bot_paper_auto_entry",
    ]



def test_standalone_worker_stops_if_quote_feed_startup_fails(monkeypatch):
    import api.database as database
    import api.paper_worker as worker
    from core import nobitex_ws

    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "false")
    monkeypatch.setattr(database, "init_db", lambda: None)
    monkeypatch.setattr(
        nobitex_ws, "start_nobitex_ws_background_thread",
        lambda: (_ for _ in ()).throw(RuntimeError("feed startup failed")),
    )

    scheduler_instances = []

    class FakeScheduler:
        def __init__(self, **kwargs):
            self.started = False
            self.jobs = []
            scheduler_instances.append(self)

        def add_job(self, func, trigger, **kwargs):
            self.jobs.append(kwargs["id"])

        def start(self):
            self.started = True

    monkeypatch.setattr(worker, "BlockingScheduler", FakeScheduler)

    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 3
    assert len(scheduler_instances) == 1
    assert scheduler_instances[0].jobs == ["trading_bot_paper_position_manager"]
    assert scheduler_instances[0].started is False
    # No scheduler starts without the quote feed.


def test_auto_entry_worker_is_disabled_by_default(monkeypatch):
    from api.paper_worker import auto_entry_worker_enabled

    monkeypatch.delenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", raising=False)
    assert auto_entry_worker_enabled() is False



@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("7", {7}),
        ("7,8", {7, 8}),
        (" 7 , 8 ", {7, 8}),
    ],
)
def test_configured_paper_worker_session_scope(monkeypatch, raw, expected):
    from api.paper_worker import configured_session_ids

    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_SESSION_IDS", raw)
    assert configured_session_ids() == expected


@pytest.mark.parametrize(
    "raw",
    ["", "7,", ",7", "0", "-7", "7,7", "all", "7.0"],
)
def test_configured_paper_worker_rejects_invalid_session_scope(monkeypatch, raw):
    from api.paper_worker import configured_session_ids

    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_SESSION_IDS", raw)
    with pytest.raises(ValueError):
        configured_session_ids()


def test_configured_paper_worker_session_scope_is_unrestricted_only_when_unset(monkeypatch):
    from api.paper_worker import configured_session_ids

    monkeypatch.delenv("TRADING_BOT_PAPER_WORKER_SESSION_IDS", raising=False)
    assert configured_session_ids() is None



def test_paper_worker_rejects_auto_entry_with_explicit_session_scope(monkeypatch):
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_SESSION_IDS", "7")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 5
