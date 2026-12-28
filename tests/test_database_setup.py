import tempfile
import unittest
from pathlib import Path

from database import init_db, get_connection


class DatabaseSetupTests(unittest.TestCase):
    def test_initialization_is_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "nested" / "test.db"

            init_db(path)

            db = get_connection(path)
            try:
                db.execute(
                    "INSERT INTO students "
                    "(roll_number, name, class_name) "
                    "VALUES ('R1', 'Student One', 'A')"
                )
                db.commit()
            finally:
                db.close()

            init_db(path)

            db = get_connection(path)
            try:
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
                    1
                )
                self.assertEqual(
                    db.execute("PRAGMA foreign_keys").fetchone()[0],
                    1
                )
                self.assertEqual(
                    db.execute("PRAGMA integrity_check").fetchone()[0],
                    "ok"
                )
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
