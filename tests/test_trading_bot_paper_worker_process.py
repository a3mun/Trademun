import pytest
from sqlalchemy import create_engine

from api.paper_worker import worker_enabled, main


def _patch_worker_runtime(monkeypatch, worker):
    class FakeEngine:
        def __init__(self):
            self.disposed = False

        def dispose(self):
            self.disposed = True

    engine = FakeEngine()
    monkeypatch.setattr(worker, "get_worker_engine", lambda: engine)
    monkeypatch.setattr(worker, "validate_worker_database", lambda *_args, **_kwargs: None)
    return engine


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


def test_paper_worker_main_exits_before_database_preflight_when_disabled(monkeypatch):
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "false")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_auto_entry_worker_requires_position_manager(monkeypatch):
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "false")
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "false")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_standalone_worker_does_not_schedule_auto_entry_when_flag_is_false(monkeypatch):
    import api.paper_worker as worker
    from core import nobitex_ws

    engine = _patch_worker_runtime(monkeypatch, worker)
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "false")
    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS", "true")
    ws_started = []

    class FakeWsThread:
        def is_alive(self):
            return True

    def start_ws():
        ws_started.append(True)
        return FakeWsThread()

    monkeypatch.setattr(nobitex_ws, "start_nobitex_ws_background_thread", start_ws)
    cleanup = {}
    monkeypatch.setattr(
        nobitex_ws,
        "stop_nobitex_ws_background_thread",
        lambda *, timeout: cleanup.update({"stopped": True, "timeout": timeout}) or True,
    )
    captured = {}

    class FakeScheduler:
        def __init__(self, **kwargs):
            captured["timezone"] = kwargs.get("timezone")
            captured["jobs"] = []

        def add_job(self, func, trigger, **kwargs):
            captured["jobs"].append(kwargs["id"])

        def start(self):
            import signal
            captured["started"] = True
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

        def shutdown(self, wait=False):
            captured["shutdown"] = True

    monkeypatch.setattr(worker, "BlockingScheduler", FakeScheduler)
    previous_sigterm_handler = __import__("signal").getsignal(__import__("signal").SIGTERM)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 128 + __import__("signal").SIGTERM
    assert __import__("signal").getsignal(__import__("signal").SIGTERM) is previous_sigterm_handler
    assert captured["timezone"] == "UTC"
    assert captured["started"] is True
    assert captured["shutdown"] is True
    assert ws_started == [True]
    assert captured["jobs"] == [
        "trading_bot_paper_position_manager",
        "trading_bot_paper_quote_exit_manager",
    ]
    assert engine.disposed is True
    assert cleanup == {"stopped": True, "timeout": 5.0}


def test_standalone_worker_keeps_candle_manager_if_quote_feed_startup_fails(monkeypatch):
    import api.paper_worker as worker
    from core import nobitex_ws

    engine = _patch_worker_runtime(monkeypatch, worker)
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "false")
    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS", "true")
    monkeypatch.setattr(
        nobitex_ws,
        "start_nobitex_ws_background_thread",
        lambda: (_ for _ in ()).throw(RuntimeError("feed startup failed")),
    )

    captured = {}

    class FakeScheduler:
        def __init__(self, **kwargs):
            self.jobs = []
            captured["jobs"] = self.jobs
            captured["timezone"] = kwargs.get("timezone")

        def add_job(self, func, trigger, **kwargs):
            self.jobs.append(kwargs["id"])

        def start(self):
            captured["started"] = True

        def shutdown(self, wait=False):
            captured["shutdown"] = True

    monkeypatch.setattr(worker, "BlockingScheduler", FakeScheduler)
    main()

    assert captured["timezone"] == "UTC"
    assert captured["started"] is True
    assert captured["shutdown"] is True
    assert captured["jobs"] == [
        "trading_bot_paper_position_manager",
        "trading_bot_paper_quote_exit_manager",
    ]
    assert engine.disposed is True



def test_paper_worker_refuses_unrestricted_sessions_by_default(monkeypatch):
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "false")
    monkeypatch.delenv("TRADING_BOT_PAPER_WORKER_SESSION_IDS", raising=False)
    monkeypatch.delenv("TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS", raising=False)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 7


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


def test_paper_worker_allows_auto_entry_with_explicit_session_scope(monkeypatch):
    import api.paper_worker as worker
    from core import nobitex_ws

    engine = _patch_worker_runtime(monkeypatch, worker)
    monkeypatch.setenv("TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", "true")
    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_SESSION_IDS", "7")
    monkeypatch.setenv("TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS", "false")

    class FakeWsThread:
        def is_alive(self):
            return True

    monkeypatch.setattr(
        nobitex_ws, "start_nobitex_ws_background_thread", lambda: FakeWsThread()
    )
    captured = {"jobs": []}

    class FakeScheduler:
        def __init__(self, **kwargs):
            pass

        def add_job(self, func, trigger, **kwargs):
            captured["jobs"].append(kwargs["id"])

        def start(self):
            captured["started"] = True

        def shutdown(self, wait=False):
            captured["shutdown"] = True

    monkeypatch.setattr(worker, "BlockingScheduler", FakeScheduler)
    main()

    assert captured["started"] is True
    assert captured["shutdown"] is True
    assert captured["jobs"] == [
        "trading_bot_paper_position_manager",
        "trading_bot_paper_quote_exit_manager",
        "trading_bot_paper_auto_entry",
    ]
    assert worker.configured_session_ids() == {7}
    assert engine.disposed is True


def test_worker_database_preflight_fails_closed_when_paper_schema_is_missing():
    from api.paper_worker import WorkerDatabaseError, validate_worker_database

    engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(WorkerDatabaseError, match="schema_missing_tables"):
            validate_worker_database(engine)
    finally:
        engine.dispose()
