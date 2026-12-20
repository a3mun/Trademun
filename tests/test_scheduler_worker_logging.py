from api import scheduler_worker


def setup_function():
    scheduler_worker._quote_worker_last_summary_at = None
    scheduler_worker._quote_worker_last_error_at = None


def test_quote_worker_summary_is_rate_limited_to_once_per_minute():
    quiet = {"fills": 0, "closed_positions": 0, "errors": 0}

    assert scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=100)
    assert not scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=102)
    assert not scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=159)
    assert scheduler_worker._should_log_paper_quote_worker_cycle(quiet, now_monotonic=160)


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
