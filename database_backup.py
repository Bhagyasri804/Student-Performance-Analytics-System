import os
import sqlite3
from pathlib import Path

def create_database_backup(source_path, destination_path):
    """Create a consistent SQLite snapshot with exclusive, private output."""
    source_path = Path(source_path).resolve()
    destination_path = Path(destination_path)
    if not source_path.is_file():
        raise FileNotFoundError("Source database does not exist.")
    if destination_path.resolve() == source_path:
        raise ValueError("Backup path must differ from the source database.")
    if not destination_path.parent.is_dir():
        raise FileNotFoundError("Backup directory does not exist.")

    # An exclusive create prevents accidental replacement of an existing file.
    fd = os.open(destination_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    source = destination = None
    try:
        source = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
        destination = sqlite3.connect(destination_path)
        source.backup(destination)
        destination.commit()
        result = destination.execute("PRAGMA integrity_check").fetchone()
        if result is None or result[0] != "ok":
            raise sqlite3.DatabaseError("Backup integrity check failed.")
    except Exception:
        if destination is not None:
            destination.close()
            destination = None
        destination_path.unlink(missing_ok=True)
        raise
    finally:
        if source is not None:
            source.close()
        if destination is not None:
            destination.close()
    return destination_path
