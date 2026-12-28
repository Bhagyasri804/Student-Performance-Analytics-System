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

    def test_init_db_cli_reports_success_and_preserves_data(self):
        from app import create_app

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cli-init.db"
            app = create_app({
                "TESTING": True,
                "DATABASE": str(path),
                "SECRET_KEY": "test-secret",
            })

            runner = app.test_cli_runner()
            result = runner.invoke(args=["init-db"])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn(
                "Student analytics database initialized successfully.",
                result.output
            )

            db = get_connection(path)
            try:
                self.assertEqual(
                    db.execute("PRAGMA integrity_check").fetchone()[0],
                    "ok"
                )
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM students").fetchone()[0],
                    0
                )
            finally:
                db.close()

