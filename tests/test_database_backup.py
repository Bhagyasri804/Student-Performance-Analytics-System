import tempfile
import unittest
from pathlib import Path
from database import init_db,get_connection
from database_backup import create_database_backup
class DatabaseBackupTests(unittest.TestCase):
    def test_snapshot_contains_committed_data(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/"source.sqlite"
            backup=Path(temp)/"backup.sqlite"
            init_db(source)
            connection=get_connection(source)
            try:
                connection.execute("INSERT INTO students (roll_number,name,class_name) VALUES ('B1','Backup Learner','A')")
                connection.commit()
            finally:
                connection.close()
            create_database_backup(source,backup)
            copied=get_connection(backup)
            try:
                self.assertEqual(copied.execute("SELECT name FROM students").fetchone()[0],"Backup Learner")
                self.assertEqual(copied.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            finally:
                copied.close()
    def test_existing_files_and_missing_source_are_safe(self):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)
            source=directory/"source.sqlite"
            init_db(source)
            existing=directory/"existing"
            existing.write_text("keep")
            with self.assertRaises(FileExistsError):
                create_database_backup(source,existing)
            self.assertEqual(existing.read_text(),"keep")
            with self.assertRaises(ValueError):
                create_database_backup(source,source)
            with self.assertRaises(FileNotFoundError):
                create_database_backup(directory/"missing",directory/"backup")
            self.assertFalse((directory/"backup").exists())

    def test_missing_destination_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            source = directory / "source.sqlite"
            destination = directory / "missing" / "backup.sqlite"
            init_db(source)

            with self.assertRaises(FileNotFoundError):
                create_database_backup(source, destination)

            self.assertFalse(destination.exists())

    def test_failed_backup_removes_partial_destination(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            source = directory / "source.sqlite"
            destination = directory / "backup.sqlite"
            init_db(source)

            real_connect = sqlite3.connect
            source_connection = real_connect(
                source.as_uri() + "?mode=ro", uri=True
            )
            closed_destination = real_connect(":memory:")
            closed_destination.close()

            from unittest.mock import patch
            with patch(
                "database_backup.sqlite3.connect",
                side_effect=[source_connection, closed_destination]
            ):
                with self.assertRaises(sqlite3.ProgrammingError):
                    create_database_backup(source, destination)

            self.assertFalse(destination.exists())
