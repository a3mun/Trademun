"""Run the local FastAPI and Paper position worker as one supervised pair.

This is deliberately separate from api.scheduler_worker: local bot validation
must not start unrelated production-style scheduled jobs.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from urllib.parse import unquote

DEFAULT_DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8001
API_START_TIMEOUT_SECONDS = 60.0
HEALTH_POLL_SECONDS = 1.0


def sqlite_database_path(database_url: str, *, root: Path) -> Path:
    """Resolve a local SQLite URL and reject remote or in-memory databases."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise ValueError("local_paper_runner_requires_sqlite_database")
    raw_path = unquote(database_url[len(prefix):])
    if not raw_path or raw_path == ":memory:":
        raise ValueError("local_paper_runner_requires_file_database")
    path = Path(raw_path)
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def validate_database_url(database_url: str, *, root: Path) -> Path:
    path = sqlite_database_path(database_url, root=root)
    primary_database = (root / "data" / "trademun.db").resolve()
    if path == primary_database:
        raise ValueError(
            "refusing_primary_database_use_data_trading_bot_local_qa_db"
        )
    if path == root.resolve():
        raise ValueError("invalid_database_path")
    return path


def parse_session_ids(raw: str | None) -> set[int] | None:
    """Parse an optional comma-separated allowlist without accepting empty values."""
    if raw is None:
        return None
    parts = [part.strip() for part in raw.split(",")]
    if not parts or any(not part.isdecimal() or int(part) <= 0 for part in parts):
        raise ValueError("invalid_session_ids")
    result = {int(part) for part in parts}
    if len(result) != len(parts):
        raise ValueError("duplicate_session_ids")
    return result


def build_child_environment(
    database_url: str,
    base: dict[str, str] | None = None,
    session_ids: set[int] | None = None,
) -> dict[str, str]:
    """Give API and Paper worker identical, safe process-level configuration."""
    env = dict(os.environ if base is None else base)
    env.update(
        {
            "DATABASE_URL": database_url,
            "SCHEDULER_ENABLED": "false",
            "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED": "true",
            "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED": "false",
            "TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED": "false",
            "DISABLE_NOTIFICATIONS": "true",
            "PYTHONUNBUFFERED": "1",
        }
    )
    if session_ids is not None:
        if not session_ids or any(not isinstance(value, int) or value <= 0 for value in session_ids):
            raise ValueError("invalid_session_ids")
        env["TRADING_BOT_PAPER_WORKER_SESSION_IDS"] = ",".join(
            str(value) for value in sorted(session_ids)
        )
        env["TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS"] = "false"
    else:
        # This runner has already rejected the primary DB and accepts only the
        # isolated local QA database, so all QA sessions may be managed.
        env.pop("TRADING_BOT_PAPER_WORKER_SESSION_IDS", None)
        env["TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS"] = "true"
    return env


def wait_for_api(process: subprocess.Popen, health_url: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    last_error = "not_checked"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"api_process_exited_before_healthcheck:{process.returncode}")
        try:
            with urlopen(health_url, timeout=2) as response:
                if 200 <= response.status < 300:
                    return
                last_error = f"http_{response.status}"
        except (OSError, URLError) as exc:
            last_error = type(exc).__name__
        time.sleep(HEALTH_POLL_SECONDS)
    raise TimeoutError(f"api_healthcheck_timeout:{last_error}")


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run(args: argparse.Namespace, *, root: Path | None = None) -> int:
    project_root = (root or Path(__file__).resolve().parents[1]).resolve()
    database_path = validate_database_url(args.database_url, root=project_root)
    try:
        session_ids = parse_session_ids(args.session_ids)
        env = build_child_environment(args.database_url, session_ids=session_ids)
    except ValueError as exc:
        print(f"[LocalPaper] ERROR: {exc}", file=sys.stderr, flush=True)
        return 2
    database_path.parent.mkdir(parents=True, exist_ok=True)

    api_process: subprocess.Popen | None = None
    paper_process: subprocess.Popen | None = None
    health_url = f"http://{args.host}:{args.port}/health"

    print(f"[LocalPaper] database={database_path}", flush=True)
    print(
        f"[LocalPaper] auto-entry=disabled; opportunity-scanner=disabled; "
        f"session_scope={sorted(session_ids) if session_ids is not None else 'all QA sessions'}",
        flush=True,
    )
    print("[LocalPaper] starting API (without reload)...", flush=True)
    try:
        api_process = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "api.main:app",
                "--host", args.host, "--port", str(args.port),
                "--workers", "1", "--lifespan", "on",
            ],
            cwd=project_root,
            env=env,
        )
        wait_for_api(api_process, health_url, args.api_timeout)
        print("[LocalPaper] API healthy; starting Paper position worker...", flush=True)

        paper_process = subprocess.Popen(
            [sys.executable, "-m", "api.paper_worker"],
            cwd=project_root,
            env=env,
        )
        time.sleep(2)
        if paper_process.poll() is not None:
            raise RuntimeError(
                f"paper_worker_exited_during_startup:{paper_process.returncode}"
            )
        print(
            f"[LocalPaper] running api_pid={api_process.pid} "
            f"paper_worker_pid={paper_process.pid}; press Ctrl+C to stop both",
            flush=True,
        )

        while True:
            api_code = api_process.poll()
            paper_code = paper_process.poll()
            if api_code is not None:
                raise RuntimeError(f"api_process_exited:{api_code}")
            if paper_code is not None:
                raise RuntimeError(f"paper_worker_process_exited:{paper_code}")
            time.sleep(1)
    except KeyboardInterrupt:
        print("[LocalPaper] stopping both processes...", flush=True)
        return 0
    except Exception as exc:
        print(f"[LocalPaper] ERROR: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        stop_process(paper_process)
        stop_process(api_process)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run local API and Paper position management against an isolated SQLite database."
    )
    parser.add_argument("--database-url", default=DEFAULT_DATABASE_URL)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--api-timeout", type=float, default=API_START_TIMEOUT_SECONDS)
    parser.add_argument(
        "--session-ids",
        help="Optional comma-separated Paper session allowlist (for example: 7).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(run(parse_args()))
