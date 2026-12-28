import sqlite3
import tempfile
import unittest
from pathlib import Path
from database import init_db, get_connection
class DatabaseSetupTests(unittest.TestCase):
    def test_initialization_is_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"nested"/"test.db"
            init_db(path)
            with get_connection(path) as db:
                db.execute("INSERT INTO students (roll_number,name,class_name) VALUES ('R1','Student One','A')")
            init_db(path)
            with get_connection(path) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM students").fetchone()[0],1)
                self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0],1)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
