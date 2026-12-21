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



def test_backup_filename_validation_accepts_current_and_legacy_names():
    from services.backup import is_valid_backup_filename

    assert is_valid_backup_filename("Trademun_Backup_20261221_043000.sql.gz")
    assert is_valid_backup_filename("Trademun_Backup_14050912_115726.sql.gz")
    assert is_valid_backup_filename("Trademun_Backup_pre_dedup_20261202_212011.sql.gz")
    assert not is_valid_backup_filename("../Trademun_Backup_20261221_043000.sql.gz")
    assert not is_valid_backup_filename("Trademun_Backup_20261221_043000.sql.gz/../../.env")
    assert not is_valid_backup_filename("Trademun_Backup_20261221_043000.zip")
    assert not is_valid_backup_filename("Trademun_Backup_20261221_043000.sql.gz\\\\evil")


def test_resolve_backup_file_rejects_symlinks_and_outside_paths(tmp_path):
    import pytest
    from services.backup import resolve_backup_file

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    outside = tmp_path / "outside.sql.gz"
    outside.write_bytes(b"private")
    link = backup_dir / "Trademun_Backup_20261221_043000.sql.gz"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable on this platform")

    with pytest.raises(ValueError):
        resolve_backup_file(backup_dir, link.name)


def test_resolve_backup_file_returns_only_regular_backup_inside_directory(tmp_path):
    from services.backup import resolve_backup_file

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    archive = backup_dir / "Trademun_Backup_20261221_043000.sql.gz"
    archive.write_bytes(b"archive")
    assert resolve_backup_file(backup_dir, archive.name) == archive.resolve()



def test_backup_admin_gate_allows_only_configured_primary_admin(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from fastapi import HTTPException
    from api.config import settings
    from api.routers.admin import _require_main_admin

    monkeypatch.setattr(settings, "ADMIN_PHONES", "09123456789,09129876543")
    _require_main_admin(SimpleNamespace(phone="09123456789"))

    with pytest.raises(HTTPException) as exc:
        _require_main_admin(SimpleNamespace(phone="09129876543"))
    assert exc.value.status_code == 403


def test_backup_admin_gate_fails_closed_without_valid_primary_phone(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from fastapi import HTTPException
    from api.config import settings
    from api.routers.admin import _require_main_admin

    monkeypatch.setattr(settings, "ADMIN_PHONES", "")
    with pytest.raises(HTTPException) as exc:
        _require_main_admin(SimpleNamespace(phone="09123456789"))
    assert exc.value.status_code == 403



def test_backup_creation_collision_never_overwrites_or_deletes_existing_archive(tmp_path):
    import pytest

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = data_dir / "trademun.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE sample (value TEXT)")
    connection.execute("INSERT INTO sample VALUES ('safe')")
    connection.commit()
    connection.close()

    backup_dir = data_dir / "backups"
    backup_dir.mkdir()
    existing = backup_dir / "Trademun_Backup_collision.sql.gz"
    existing.write_bytes(b"keep-this-file")

    with pytest.raises(FileExistsError):
        create_compressed_database_backup(
            tmp_path, backup_dir, engine=None, is_sqlite=True, timestamp="collision"
        )

    assert existing.read_bytes() == b"keep-this-file"
    assert not list(backup_dir.glob(".tmp_backup_*"))
