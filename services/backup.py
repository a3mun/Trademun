"""Shared, consistent database backup helpers."""
import gzip
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path


def create_compressed_database_backup(base_dir, backup_dir, engine, is_sqlite, timestamp):
    """Create a compressed, consistent database snapshot and return its path."""
    base_dir = Path(base_dir)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        os.chmod(backup_dir, 0o700)
    raw_path = None
    archive_path = None
    try:
        if is_sqlite:
            db_path = base_dir / "data" / "trademun.db"
            if not db_path.is_file():
                raise FileNotFoundError("SQLite database not found")
            raw_path = backup_dir / f".tmp_backup_{timestamp}.db"
            source = sqlite3.connect(str(db_path), timeout=30)
            target = sqlite3.connect(str(raw_path))
            if os.name == "posix":
                os.chmod(raw_path, 0o600)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            verification_db = sqlite3.connect(str(raw_path))
            try:
                integrity = verification_db.execute("PRAGMA integrity_check").fetchone()
            finally:
                verification_db.close()
            if not integrity or integrity[0] != "ok":
                raise RuntimeError("SQLite backup integrity check failed")
            extension = "db"
        else:
            raw_path = backup_dir / f".tmp_backup_{timestamp}.sql"
            url = engine.url
            command = ["pg_dump", "-U", str(url.username)]
            if url.host:
                command += ["-h", str(url.host)]
            if url.port:
                command += ["-p", str(url.port)]
            command.append(str(url.database))
            env = os.environ.copy()
            if url.password:
                env["PGPASSWORD"] = str(url.password)
            with raw_path.open("wb") as output:
                if os.name == "posix":
                    os.chmod(raw_path, 0o600)
                result = subprocess.run(command, stdout=output, stderr=subprocess.PIPE,
                                        env=env, timeout=900, check=False)
            if result.returncode:
                raise RuntimeError("pg_dump failed")
            extension = "sql"

        archive_path = backup_dir / f"Trademun_Backup_{timestamp}.{extension}.gz"
        with raw_path.open("rb") as source, gzip.open(archive_path, "wb") as target:
            shutil.copyfileobj(source, target)
        if not archive_path.is_file() or archive_path.stat().st_size <= 0:
            raise RuntimeError("Backup archive is empty")
        if os.name == "posix":
            os.chmod(archive_path, 0o600)
        with gzip.open(archive_path, "rb") as verification_stream:
            while verification_stream.read(1024 * 1024):
                pass
        return archive_path
    except Exception:
        if archive_path and archive_path.exists():
            archive_path.unlink(missing_ok=True)
        raise
    finally:
        if raw_path and raw_path.exists():
            raw_path.unlink(missing_ok=True)
