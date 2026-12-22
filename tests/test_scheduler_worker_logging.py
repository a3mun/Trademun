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
