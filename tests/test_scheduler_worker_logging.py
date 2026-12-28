import signal

import pytest

from api import scheduler_worker


def setup_function():
    scheduler_worker._quote_worker_last_summary_at = None
    scheduler_worker._quote_worker_last_error_at = None


def test_quote_worker_summary_is_rate_limited_to_once_per_five_minutes():
    quiet = {"fills": 0, "closed_positions": 0, "errors": 0}

    assert scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=100)
    assert not scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=102)
    assert not scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=159)
    assert scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=400)


def test_quote_worker_logs_meaningful_fill_immediately():
    quiet = {"fills": 0, "closed_positions": 0, "errors": 0}
    fill = {"fills": 1, "closed_positions": 0, "errors": 0}

    assert scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=100)
    assert scheduler_worker._should_log_paper_quote_worker_cycle(fill, now_monotonic=102)
    assert not scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=103)


def test_quote_worker_rate_limits_repeated_errors_but_logs_first_error():
    error = {"fills": 0, "closed_positions": 0, "errors": 1}

    assert scheduler_worker._should_log_paper_quote_worker_cycle(error, now_monotonic=100)
    assert not scheduler_worker._should_log_paper_quote_worker_cycle(error, now_monotonic=102)
    assert scheduler_worker._should_log_paper_quote_worker_cycle(error, now_monotonic=160)



def setup_periodic_worker_logging():
    scheduler_worker._periodic_worker_last_summary_at.clear()
    scheduler_worker._periodic_worker_last_error_at.clear()


def test_quiet_position_worker_cycles_are_sampled_every_five_minutes():
    setup_periodic_worker_logging()
    quiet = {"processed": 0, "expired_positions": 0, "errors": 0}

    assert scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", quiet, meaningful_keys=("processed", "expired_positions"),
        now_monotonic=100,
    )
    assert not scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", quiet, meaningful_keys=("processed", "expired_positions"),
        now_monotonic=200,
    )
    assert scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", quiet, meaningful_keys=("processed", "expired_positions"),
        now_monotonic=400,
    )


def test_position_worker_logs_meaningful_processing_immediately():
    setup_periodic_worker_logging()
    quiet = {"processed": 0, "expired_positions": 0, "errors": 0}
    meaningful = {"processed": 0, "positions_closed": 0, "take_profit_fills": 1, "expired_positions": 0, "errors": 0}

    assert scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", quiet, meaningful_keys=("take_profit_fills",), now_monotonic=100,
    )
    assert scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", meaningful, meaningful_keys=("take_profit_fills",), now_monotonic=101,
    )


def test_position_worker_error_logs_are_rate_limited():
    setup_periodic_worker_logging()
    error = {"errors": 1}

    assert scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", error, meaningful_keys=(), error_keys=("errors",),
        now_monotonic=100,
    )
    assert not scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", error, meaningful_keys=(), error_keys=("errors",),
        now_monotonic=110,
    )
    assert scheduler_worker._should_log_periodic_worker_cycle(
        "paper_position", error, meaningful_keys=(), error_keys=("errors",),
        now_monotonic=160,
    )

def test_scheduler_status_records_per_worker_completion_and_error(tmp_path, monkeypatch):
    import json
    from datetime import datetime
    from types import SimpleNamespace
    from api import config

    monkeypatch.setattr(config, "BASE_DIR", tmp_path)

    class FakeScheduler:
        def get_jobs(self):
            return [
                SimpleNamespace(id="trading_bot_paper_position_manager", next_run_time=None),
                SimpleNamespace(id="trading_bot_paper_quote_exit_manager", next_run_time=None),
            ]

    scheduler = FakeScheduler()
    scheduler_worker.write_scheduler_status(scheduler, SimpleNamespace(job_id="trading_bot_paper_quote_exit_manager", exception=None))
    status_path = tmp_path / "data" / "scheduler_status.json"
    payload = json.loads(status_path.read_text(encoding="utf-8"))
    quote = payload["worker_jobs"]["trading_bot_paper_quote_exit_manager"]
    assert quote["enabled"] is True
    assert quote["last_status"] == "success"
    assert datetime.fromisoformat(quote["last_completed_at"]).tzinfo is not None
    assert payload["worker_jobs"]["trading_bot_paper_auto_entry"]["enabled"] is False

    scheduler_worker.write_scheduler_status(scheduler, SimpleNamespace(job_id="trading_bot_paper_quote_exit_manager", exception=RuntimeError("private details")))
    payload = json.loads(status_path.read_text(encoding="utf-8"))
    quote = payload["worker_jobs"]["trading_bot_paper_quote_exit_manager"]
    assert quote["last_status"] == "error"
    assert quote["last_error"] == "RuntimeError"
    assert "private details" not in status_path.read_text(encoding="utf-8")

def test_position_worker_cycle_stats_are_persisted_without_sensitive_data(tmp_path, monkeypatch):
    import json
    from api import config

    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    scheduler_worker.write_worker_cycle_stats(
        "trading_bot_paper_position_manager",
        {
            "sessions_seen": 3, "positions_seen": 7, "processed": 4,
            "skip_no_new_closed_candles": 3, "positions_closed": 1,
            "errors": 0, "private_key": "must-not-be-saved",
        },
    )
    payload = json.loads((tmp_path / "data" / "scheduler_status.json").read_text(encoding="utf-8"))
    worker = payload["worker_jobs"]["trading_bot_paper_position_manager"]
    assert worker["last_cycle_status"] == "success"
    assert worker["last_cycle_stats"]["sessions_seen"] == 3
    assert worker["last_cycle_stats"]["positions_seen"] == 7
    assert worker["last_cycle_stats"]["skip_no_new_closed_candles"] == 3
    assert "private_key" not in json.dumps(payload)


def test_quote_exit_worker_cycle_stats_are_persisted_without_sensitive_data(tmp_path, monkeypatch):
    import json
    from api import config

    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    scheduler_worker.write_worker_cycle_stats(
        "trading_bot_paper_quote_exit_manager",
        {
            "sessions_seen": 2,
            "positions_seen": 9,
            "fills": 1,
            "closed_positions": 1,
            "partial_stops": 2,
            "partial_take_profits": 1,
            "stale_quotes": 3,
            "stale_trades": 4,
            "ambiguous": 1,
            "blocked_depth": 2,
            "stop_latches": 2,
            "active_symbols": 12,
            "subscribed_symbols": 12,
            "symbol_universe_overflow": 0,
            "errors": 0,
            "api_key": "must-not-be-saved",
        },
    )
    payload = json.loads((tmp_path / "data" / "scheduler_status.json").read_text(encoding="utf-8"))
    worker = payload["worker_jobs"]["trading_bot_paper_quote_exit_manager"]
    stats = worker["last_cycle_stats"]
    assert worker["last_cycle_status"] == "success"
    assert stats["positions_seen"] == 9
    assert stats["fills"] == 1
    assert stats["partial_stops"] == 2
    assert stats["stale_quotes"] == 3
    assert stats["subscribed_symbols"] == 12
    assert "api_key" not in json.dumps(payload)


def test_paper_auto_entry_worker_uses_centralized_settings(monkeypatch):
    monkeypatch.setattr(
        scheduler_worker.settings, "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", True
    )
    assert scheduler_worker._paper_auto_entry_worker_enabled() is True

    monkeypatch.setattr(
        scheduler_worker.settings, "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", False
    )
    assert scheduler_worker._paper_auto_entry_worker_enabled() is False


def test_scheduler_main_registers_paper_jobs_and_cleans_up_resources_on_exit(monkeypatch):
    from api import database, scheduler_worker
    from core import nobitex_ws

    class FakeEngine:
        def __init__(self):
            self.disposed = False

        def dispose(self):
            self.disposed = True

    class FakeScheduler:
        def __init__(self, **_kwargs):
            self.running = True
            self.jobs = captured["jobs"]

        def add_job(self, _func, _trigger, **kwargs):
            self.jobs.append(kwargs.get("id"))

        def add_listener(self, *_args, **_kwargs):
            return None

        def get_jobs(self):
            return []

        def start(self):
            import signal
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

        def shutdown(self, *, wait):
            assert wait is True
            self.running = False
            captured["scheduler_shutdown"] = True

    captured = {"jobs": []}
    engine = FakeEngine()
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(scheduler_worker, "BlockingScheduler", FakeScheduler)
    monkeypatch.setattr(
        scheduler_worker.settings,
        "TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED",
        False,
    )
    monkeypatch.setattr(
        scheduler_worker.settings, "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", True
    )
    monkeypatch.setattr(
        scheduler_worker.settings, "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", True
    )

    class FakeWsThread:
        def is_alive(self):
            return True

    monkeypatch.setattr(
        nobitex_ws,
        "start_nobitex_ws_background_thread",
        lambda: FakeWsThread(),
    )
    monkeypatch.setattr(
        nobitex_ws,
        "stop_nobitex_ws_background_thread",
        lambda *, timeout: captured.update({"ws_stopped": True, "timeout": timeout}) or True,
    )
    scheduler_worker.scheduler_instance = None
    scheduler_worker._ws_thread = None

    previous_sigterm_handler = signal.getsignal(signal.SIGTERM)
    with pytest.raises(SystemExit) as exc:
        scheduler_worker.main()

    assert exc.value.code == 128 + signal.SIGTERM
    assert __import__("signal").getsignal(__import__("signal").SIGTERM) is previous_sigterm_handler
    assert captured["scheduler_shutdown"] is True
    assert "trading_bot_paper_position_manager" in captured["jobs"]
    assert "trading_bot_paper_quote_exit_manager" in captured["jobs"]
    assert "trading_bot_paper_auto_entry" in captured["jobs"]
    assert captured["ws_stopped"] is True
    assert captured["timeout"] == 5.0
    assert engine.disposed is True
    assert scheduler_worker.scheduler_instance is None
    assert scheduler_worker._ws_thread is None



def test_auto_entry_worker_cycle_stats_are_persisted(tmp_path, monkeypatch):
    import json
    from api import config

    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    scheduler_worker.write_worker_cycle_stats(
        "trading_bot_paper_auto_entry",
        {
            "sessions_seen": 8,
            "enabled": 2,
            "created": 1,
            "duplicates": 0,
            "blocked": 1,
            "deferred": 3,
            "errors": 0,
            "api_key": "must-not-be-saved",
        },
    )
    payload = json.loads((tmp_path / "data" / "scheduler_status.json").read_text(encoding="utf-8"))
    worker = payload["worker_jobs"]["trading_bot_paper_auto_entry"]
    assert worker["last_cycle_status"] == "success"
    assert worker["last_cycle_stats"]["sessions_seen"] == 8
    assert worker["last_cycle_stats"]["enabled"] == 2
    assert worker["last_cycle_stats"]["created"] == 1
    assert worker["last_cycle_stats"]["deferred"] == 3
    assert "api_key" not in json.dumps(payload)


def test_scheduler_status_records_missed_worker_run_without_claiming_completion(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from api import config
    from apscheduler.events import EVENT_JOB_MISSED

    monkeypatch.setattr(config, "BASE_DIR", tmp_path)

    class FakeScheduler:
        def get_jobs(self):
            return [
                SimpleNamespace(id="trading_bot_paper_auto_entry", next_run_time=None),
            ]

    scheduler_worker.write_scheduler_status(
        FakeScheduler(),
        SimpleNamespace(
            job_id="trading_bot_paper_auto_entry",
            exception=None,
            code=EVENT_JOB_MISSED,
        ),
    )
    payload = json.loads((tmp_path / "data" / "scheduler_status.json").read_text(encoding="utf-8"))
    worker = payload["worker_jobs"]["trading_bot_paper_auto_entry"]
    assert payload["last_job_status"] == "skipped"
    assert payload["last_job_skip_reason"] == "misfire"
    assert worker["last_skipped_reason"] == "misfire"
    assert "last_completed_at" not in worker

def test_nightly_cache_maintenance_skips_when_latest_backup_failed(monkeypatch):
    warnings = []
    monkeypatch.setattr(
        scheduler_worker.logger,
        "warning",
        lambda msg, *args, **kwargs: warnings.append(msg % args if args else msg),
    )
    monkeypatch.setitem(scheduler_worker._last_backup_status, "ok", False)
    monkeypatch.setitem(scheduler_worker._last_backup_status, "timestamp", "20260101_030000")
    monkeypatch.setitem(scheduler_worker._last_backup_status, "archive", None)
    monkeypatch.setitem(scheduler_worker._last_backup_status, "error", "RuntimeError")

    scheduler_worker.run_nightly_cache_maintenance()

    assert any("skipped: latest auto_backup failed" in w for w in warnings)
