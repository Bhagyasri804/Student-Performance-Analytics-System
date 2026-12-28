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

    def test_connection_returns_named_rows_and_enforces_foreign_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "connection.db"
            init_db(path)

            db = get_connection(path)
            try:
                row = db.execute(
                    "SELECT 'Mahii' AS student_name"
                ).fetchone()

                self.assertEqual(row["student_name"], "Mahii")
                self.assertEqual(db.execute(
                    "PRAGMA foreign_keys"
                ).fetchone()[0], 1)

                with self.assertRaises(Exception):
                    db.execute("""
                        INSERT INTO marks
                        (student_id, subject_id, exam_name,
                         marks_obtained, max_marks)
                        VALUES (999, 999, 'Test', 50, 100)
                    """)
            finally:
                db.close()

    def test_connection_factory_returns_independent_connections(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "independent.db"
            init_db(path)

            first = get_connection(path)
            second = get_connection(path)
            try:
                self.assertIsNot(first, second)
                self.assertEqual(
                    first.execute("PRAGMA foreign_keys").fetchone()[0], 1
                )
                self.assertEqual(
                    second.execute("PRAGMA foreign_keys").fetchone()[0], 1
                )
            finally:
                first.close()
                second.close()

