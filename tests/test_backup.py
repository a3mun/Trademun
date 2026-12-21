import gzip
import sqlite3
import os
import stat

from services.backup import create_compressed_database_backup


def test_sqlite_backup_is_a_valid_compressed_snapshot(tmp_path):
    base_dir = tmp_path
    data_dir = base_dir / "data"
    data_dir.mkdir()
    db_path = data_dir / "trademun.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE sample (value TEXT)")
    connection.execute("INSERT INTO sample VALUES ('snapshot-ok')")
    connection.commit()
    connection.close()

    backup_dir = data_dir / "backups"
    archive = create_compressed_database_backup(
        base_dir, backup_dir, engine=None, is_sqlite=True, timestamp="test"
    )

    raw_db = tmp_path / "restored.db"
    raw_db.write_bytes(gzip.decompress(archive.read_bytes()))
    restored = sqlite3.connect(raw_db)
    try:
        value = restored.execute("SELECT value FROM sample").fetchone()[0]
    finally:
        restored.close()
    assert value == "snapshot-ok"
    assert not list(backup_dir.glob(".tmp_backup_*"))


def test_backup_directory_and_archive_permissions_are_private_on_posix(tmp_path):
    if os.name != "posix":
        return

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = data_dir / "trademun.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE sample (value TEXT)")
    connection.execute("INSERT INTO sample VALUES ('private')")
    connection.commit()
    connection.close()

    backup_dir = data_dir / "backups"
    archive = create_compressed_database_backup(
        tmp_path, backup_dir, engine=None, is_sqlite=True, timestamp="private-test"
    )

    assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600
