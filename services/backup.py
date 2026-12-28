"""Shared, consistent database backup helpers."""
import gzip
import hashlib
import os
import re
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
    raw_created = False
    archive_created = False
    try:
        if is_sqlite:
            db_path = base_dir / "data" / "trademun.db"
            if not db_path.is_file():
                raise FileNotFoundError("SQLite database not found")
            raw_path = backup_dir / f".tmp_backup_{timestamp}.db"
            raw_fd = _create_private_file(raw_path)
            raw_created = True
            os.close(raw_fd)
            source = sqlite3.connect(str(db_path), timeout=30)
            target = sqlite3.connect(str(raw_path))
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
            raw_fd = _create_private_file(raw_path)
            raw_created = True
            command = ["pg_dump", "-U", str(url.username)]
            if url.host:
                command += ["-h", str(url.host)]
            if url.port:
                command += ["-p", str(url.port)]
            command.append(str(url.database))
            env = os.environ.copy()
            if url.password:
                env["PGPASSWORD"] = str(url.password)
            with os.fdopen(raw_fd, "wb") as output:
                result = subprocess.run(command, stdout=output, stderr=subprocess.PIPE,
                                        env=env, timeout=900, check=False)
            if result.returncode:
                raise RuntimeError("pg_dump failed")
            extension = "sql"

        archive_path = backup_dir / f"Trademun_Backup_{timestamp}.{extension}.gz"
        archive_fd = _create_private_file(archive_path)
        archive_created = True
        with os.fdopen(archive_fd, "wb") as archive_file:
            with raw_path.open("rb") as source, gzip.GzipFile(
                fileobj=archive_file, mode="wb"
            ) as target:
                shutil.copyfileobj(source, target)
        if not archive_path.is_file() or archive_path.stat().st_size <= 0:
            raise RuntimeError("Backup archive is empty")
        with gzip.open(archive_path, "rb") as verification_stream:
            while verification_stream.read(1024 * 1024):
                pass
        sha256 = hashlib.sha256()
        with archive_path.open("rb") as digest_stream:
            while chunk := digest_stream.read(1024 * 1024):
                sha256.update(chunk)
        checksum_path = archive_path.with_name(f"{archive_path.name}.sha256")
        checksum_fd = _create_private_file(checksum_path)
        with os.fdopen(checksum_fd, "w", encoding="utf-8") as checksum_file:
            checksum_file.write(f"{sha256.hexdigest()}  {archive_path.name}\n")
        return archive_path
    except Exception:
        if archive_created and archive_path and archive_path.exists():
            archive_path.unlink(missing_ok=True)
        raise
    finally:
        if raw_created and raw_path and raw_path.exists():
            raw_path.unlink(missing_ok=True)


# Only these historical/current archive formats are accepted by admin endpoints.
_BACKUP_FILENAME_RE = re.compile(
    r"^Trademun_Backup_(?:[0-9]{8}_[0-9]{6}|pre_dedup_[0-9]{8}_[0-9]{6})\.(?:sql|db)\.gz$"
)


def is_valid_backup_filename(name):
    """Return True only for a plain filename matching a supported backup format."""
    return (
        isinstance(name, str)
        and len(name) <= 96
        and _BACKUP_FILENAME_RE.fullmatch(name) is not None
        and Path(name).name == name
        and "/" not in name
        and "\\" not in name
    )

def resolve_backup_file(backup_dir, name):
    """Resolve an existing regular backup file without following symlinks."""
    if not is_valid_backup_filename(name):
        raise ValueError("invalid backup filename")
    backup_dir = Path(backup_dir)
    if backup_dir.is_symlink():
        raise ValueError("backup directory symlinks are not allowed")
    backup_dir = backup_dir.resolve(strict=True)
    if not backup_dir.is_dir():
        raise ValueError("backup path is not a directory")
    candidate = backup_dir / name
    if candidate.is_symlink():
        raise ValueError("backup symlinks are not allowed")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != backup_dir or not resolved.is_file():
        raise ValueError("backup path is outside the backup directory")
    return resolved


def _create_private_file(path):
    """Create a new file with private permissions from its first filesystem entry."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(str(path), flags, 0o600)
    return fd
