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

    def test_legacy_teacher_profiles_are_linked_or_created(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy-teachers.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    role TEXT NOT NULL
                );

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (1, 'Updated Teacher', 'teacher1@school.edu', 'Teacher'),
                    (2, 'New Teacher', 'teacher2@school.edu', 'Teacher');

                INSERT INTO teachers
                    (id, full_name, email)
                VALUES
                    (10, 'Old Teacher', 'TEACHER1@school.edu');
            """)
            legacy.commit()
            legacy.close()

            init_db(path)

            db = get_connection(path)
            try:
                linked = db.execute(
                    "SELECT user_id, full_name FROM teachers WHERE id = 10"
                ).fetchone()
                self.assertEqual(linked["user_id"], 1)
                self.assertEqual(linked["full_name"], "Updated Teacher")

                created = db.execute(
                    "SELECT user_id, full_name, email FROM teachers "
                    "WHERE user_id = 2"
                ).fetchone()
                self.assertIsNotNone(created)
                self.assertEqual(created["full_name"], "New Teacher")
                self.assertEqual(created["email"], "teacher2@school.edu")

                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
                    2
                )
            finally:
                db.close()

    def test_legacy_users_table_adds_columns_and_unique_indexes(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy-users.db"
            legacy = sqlite3.connect(path)
            legacy.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT
                )
            """)
            legacy.commit()
            legacy.close()

            init_db(path)

            db = get_connection(path)
            try:
                columns = {
                    row["name"]
                    for row in db.execute("PRAGMA table_info(users)")
                }
                self.assertTrue({
                    "full_name", "email", "username", "password_hash",
                    "role", "student_id", "created_at"
                }.issubset(columns))

                indexes = {
                    row["name"]
                    for row in db.execute("PRAGMA index_list(users)")
                }
                self.assertTrue({
                    "idx_users_email_nocase",
                    "idx_users_username_nocase",
                    "idx_users_student_id"
                }.issubset(indexes))

                db.execute("""
                    INSERT INTO students (roll_number, name, class_name)
                    VALUES ('M1', 'Migration Student', 'A')
                """)
                student_id = db.execute(
                    "SELECT id FROM students WHERE roll_number = 'M1'"
                ).fetchone()[0]

                db.execute("""
                    INSERT INTO users
                    (full_name, email, username, password_hash, role, student_id)
                    VALUES ('Legacy User', 'legacy@test.com', 'legacy',
                            'hash', 'Student', ?)
                """, (student_id,))
                db.commit()

                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("""
                        INSERT INTO users
                        (full_name, email, username, password_hash, role)
                        VALUES ('Duplicate Email', 'LEGACY@test.com',
                                'other', 'hash', 'Admin')
                    """)

                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("""
                        INSERT INTO users
                        (full_name, email, username, password_hash, role)
                        VALUES ('Duplicate Username', 'other@test.com',
                                'LEGACY', 'hash', 'Admin')
                    """)

                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("""
                        INSERT INTO users
                        (full_name, email, username, password_hash, role, student_id)
                        VALUES ('Duplicate Student', 'third@test.com',
                                'third', 'hash', 'Student', ?)
                    """, (student_id,))
            finally:
                db.close()

    def test_legacy_user_data_is_preserved_during_column_migration(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy-user-data.db"
            legacy = sqlite3.connect(path)
            legacy.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                )
            """)
            legacy.execute("""
                INSERT INTO users (id, full_name, email, role)
                VALUES (42, 'Existing Student', 'existing@school.edu', 'Student')
            """)
            legacy.commit()
            legacy.close()

            init_db(path)

            db = get_connection(path)
            try:
                user = db.execute(
                    "SELECT * FROM users WHERE id = 42"
                ).fetchone()

                self.assertIsNotNone(user)
                self.assertEqual(user["full_name"], "Existing Student")
                self.assertEqual(user["email"], "existing@school.edu")
                self.assertEqual(user["role"], "Student")
                self.assertEqual(user["username"], None)
                self.assertEqual(user["password_hash"], "")
                self.assertEqual(user["student_id"], None)
                self.assertIsNone(user["created_at"])
            finally:
                db.close()

    def test_legacy_users_allow_multiple_null_identity_values(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy-null-users.db"
            legacy = sqlite3.connect(path)
            legacy.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    role TEXT
                )
            """)
            legacy.executemany("""
                INSERT INTO users (id, full_name, role)
                VALUES (?, ?, ?)
            """, [
                (1, "Legacy One", "Admin"),
                (2, "Legacy Two", "Admin"),
            ])
            legacy.commit()
            legacy.close()

            init_db(path)

            db = get_connection(path)
            try:
                rows = db.execute("""
                    SELECT id, email, username, student_id
                    FROM users ORDER BY id
                """).fetchall()

                self.assertEqual(len(rows), 2)
                for row in rows:
                    self.assertIsNone(row["email"])
                    self.assertIsNone(row["username"])
                    self.assertIsNone(row["student_id"])

                db.execute("""
                    INSERT INTO users
                    (full_name, email, username, password_hash, role)
                    VALUES ('Third Admin', NULL, NULL, 'hash', 'Admin')
                """)
                db.execute("""
                    INSERT INTO users
                    (full_name, email, username, password_hash, role)
                    VALUES ('Fourth Admin', NULL, NULL, 'hash', 'Admin')
                """)
                db.commit()

                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                    4
                )
            finally:
                db.close()

    def test_legacy_user_migration_is_idempotent(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy-idempotent.db"
            legacy = sqlite3.connect(path)
            legacy.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                )
            """)
            legacy.execute("""
                INSERT INTO users (id, full_name, email, role)
                VALUES (7, 'Stable Admin', 'stable@school.edu', 'Admin')
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                rows = db.execute(
                    "SELECT id, full_name, email, username, role "
                    "FROM users"
                ).fetchall()

                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["id"], 7)
                self.assertEqual(rows[0]["full_name"], "Stable Admin")
                self.assertEqual(rows[0]["email"], "stable@school.edu")
                self.assertIsNone(rows[0]["username"])
                self.assertEqual(rows[0]["role"], "Admin")

                indexes = {
                    row["name"]
                    for row in db.execute("PRAGMA index_list(users)")
                }
                self.assertTrue({
                    "idx_users_email_nocase",
                    "idx_users_username_nocase",
                    "idx_users_student_id"
                }.issubset(indexes))
            finally:
                db.close()

    def test_partial_legacy_user_schema_preserves_existing_columns(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "partial-legacy-users.db"
            legacy = sqlite3.connect(path)
            legacy.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    email TEXT,
                    role TEXT
                )
            """)
            legacy.execute("""
                INSERT INTO users (id, email, role)
                VALUES (15, 'partial@school.edu', 'Student')
            """)
            legacy.commit()
            legacy.close()

            init_db(path)

            db = get_connection(path)
            try:
                columns = {
                    row["name"]
                    for row in db.execute("PRAGMA table_info(users)")
                }
                self.assertTrue({
                    "id", "email", "role", "full_name",
                    "username", "password_hash", "student_id",
                    "created_at"
                }.issubset(columns))

                user = db.execute(
                    "SELECT * FROM users WHERE id = 15"
                ).fetchone()

                self.assertEqual(user["email"], "partial@school.edu")
                self.assertEqual(user["role"], "Student")
                self.assertEqual(user["full_name"], "")
                self.assertEqual(user["password_hash"], "")
                self.assertIsNone(user["username"])
                self.assertIsNone(user["student_id"])
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                    1
                )
            finally:
                db.close()

    def test_teacher_backfill_preserves_existing_profile_details(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "teacher-profile-details.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                );

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES (25, 'Current Teacher Name',
                        'details@school.edu', 'Teacher');

                INSERT INTO teachers
                    (id, employee_id, full_name, email,
                     department, created_at)
                VALUES
                    (40, 'EMP-040', 'Old Teacher Name',
                     'DETAILS@school.edu', 'Mathematics',
                     '2024-01-15 10:30:00');
            """)
            legacy.commit()
            legacy.close()

            init_db(path)

            db = get_connection(path)
            try:
                teacher = db.execute("""
                    SELECT user_id, employee_id, full_name,
                           email, department, created_at
                    FROM teachers WHERE id = 40
                """).fetchone()

                self.assertEqual(teacher["user_id"], 25)
                self.assertEqual(teacher["employee_id"], "EMP-040")
                self.assertEqual(
                    teacher["full_name"], "Current Teacher Name"
                )
                self.assertEqual(teacher["email"], "DETAILS@school.edu")
                self.assertEqual(teacher["department"], "Mathematics")
                self.assertEqual(
                    teacher["created_at"], "2024-01-15 10:30:00"
                )
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
                    1
                )
            finally:
                db.close()

    def test_teacher_backfill_creates_profiles_for_null_emails(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "null-email-teachers.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (31, 'Teacher Without Email A', NULL, 'Teacher'),
                    (32, 'Teacher Without Email B', NULL, 'Teacher');

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                profiles = db.execute("""
                    SELECT user_id, full_name, email
                    FROM teachers
                    WHERE user_id IN (31, 32)
                    ORDER BY user_id
                """).fetchall()

                self.assertEqual(len(profiles), 2)
                self.assertEqual(profiles[0]["user_id"], 31)
                self.assertEqual(
                    profiles[0]["full_name"], "Teacher Without Email A"
                )
                self.assertIsNone(profiles[0]["email"])
                self.assertEqual(profiles[1]["user_id"], 32)
                self.assertEqual(
                    profiles[1]["full_name"], "Teacher Without Email B"
                )
                self.assertIsNone(profiles[1]["email"])
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
                    2
                )
            finally:
                db.close()


    def test_teacher_backfill_preserves_already_linked_profiles(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "linked-teachers.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (41, 'Linked Teacher Updated', 'linked@school.edu', 'Teacher'),
                    (42, 'New Teacher', 'new@school.edu', 'Teacher');

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );

                INSERT INTO teachers
                    (id, user_id, employee_id, full_name, email,
                     department, created_at)
                VALUES
                    (50, 41, 'EMP-050', 'Original Linked Teacher',
                     'original@school.edu', 'Science',
                     '2024-02-10 09:00:00');
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                linked = db.execute("""
                    SELECT user_id, employee_id, full_name, email,
                           department, created_at
                    FROM teachers WHERE id = 50
                """).fetchone()

                self.assertEqual(linked["user_id"], 41)
                self.assertEqual(linked["employee_id"], "EMP-050")
                self.assertEqual(linked["full_name"], "Original Linked Teacher")
                self.assertEqual(linked["email"], "original@school.edu")
                self.assertEqual(linked["department"], "Science")
                self.assertEqual(linked["created_at"], "2024-02-10 09:00:00")

                created = db.execute("""
                    SELECT user_id, full_name, email
                    FROM teachers WHERE user_id = 42
                """).fetchone()

                self.assertIsNotNone(created)
                self.assertEqual(created["full_name"], "New Teacher")
                self.assertEqual(created["email"], "new@school.edu")

                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
                    2
                )
            finally:
                db.close()

    def test_teacher_backfill_ignores_non_teacher_users(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "non-teacher-users.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (61, 'Student User', 'student@school.edu', 'Student'),
                    (62, 'Admin User', 'admin@school.edu', 'Admin'),
                    (63, 'Teacher User', 'teacher@school.edu', 'Teacher');

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                profiles = db.execute("""
                    SELECT user_id, full_name, email
                    FROM teachers
                    ORDER BY user_id
                """).fetchall()

                self.assertEqual(len(profiles), 1)
                self.assertEqual(profiles[0]["user_id"], 63)
                self.assertEqual(profiles[0]["full_name"], "Teacher User")
                self.assertEqual(profiles[0]["email"], "teacher@school.edu")

                self.assertEqual(
                    db.execute(
                        "SELECT COUNT(*) FROM teachers WHERE user_id IN (61, 62)"
                    ).fetchone()[0],
                    0
                )
            finally:
                db.close()

    def test_teacher_backfill_creates_profiles_for_empty_emails(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "empty-email-teachers.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT,
                    role TEXT
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (71, 'Empty Email Teacher A', '', 'Teacher'),
                    (72, 'Empty Email Teacher B', '', 'Teacher');

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                profiles = db.execute("""
                    SELECT user_id, full_name, email
                    FROM teachers
                    WHERE user_id IN (71, 72)
                    ORDER BY user_id
                """).fetchall()

                self.assertEqual(len(profiles), 2)
                self.assertEqual(profiles[0]["user_id"], 71)
                self.assertEqual(
                    profiles[0]["full_name"], "Empty Email Teacher A"
                )
                self.assertEqual(profiles[0]["email"], "")
                self.assertEqual(profiles[1]["user_id"], 72)
                self.assertEqual(
                    profiles[1]["full_name"], "Empty Email Teacher B"
                )
                self.assertEqual(profiles[1]["email"], "")

                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
                    2
                )
            finally:
                db.close()

    def test_teacher_backfill_matches_multiple_mixed_case_emails(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "mixed-case-teachers.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    role TEXT NOT NULL
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (81, 'Current Teacher A', 'ALPHA@School.edu', 'Teacher'),
                    (82, 'Current Teacher B', 'beta@SCHOOL.EDU', 'Teacher');

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );

                INSERT INTO teachers
                    (id, full_name, email, department)
                VALUES
                    (91, 'Old Teacher A', 'alpha@school.EDU', 'Science'),
                    (92, 'Old Teacher B', 'BETA@school.edu', 'Mathematics');
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                profiles = db.execute("""
                    SELECT id, user_id, full_name, email, department
                    FROM teachers
                    ORDER BY id
                """).fetchall()

                self.assertEqual(len(profiles), 2)

                self.assertEqual(profiles[0]["id"], 91)
                self.assertEqual(profiles[0]["user_id"], 81)
                self.assertEqual(profiles[0]["full_name"], "Current Teacher A")
                self.assertEqual(profiles[0]["email"], "alpha@school.EDU")
                self.assertEqual(profiles[0]["department"], "Science")

                self.assertEqual(profiles[1]["id"], 92)
                self.assertEqual(profiles[1]["user_id"], 82)
                self.assertEqual(profiles[1]["full_name"], "Current Teacher B")
                self.assertEqual(profiles[1]["email"], "BETA@school.edu")
                self.assertEqual(profiles[1]["department"], "Mathematics")
            finally:
                db.close()

    def test_teacher_backfill_does_not_reuse_email_of_linked_profile(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "linked-email-conflict.db"
            legacy = sqlite3.connect(path)
            legacy.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    role TEXT NOT NULL
                );

                INSERT INTO users (id, full_name, email, role)
                VALUES
                    (100, 'Existing Linked User', 'shared@school.edu', 'Teacher'),
                    (101, 'Unlinked Teacher', 'shared@school.edu', 'Teacher');

                CREATE TABLE teachers (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    employee_id TEXT,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    department TEXT,
                    created_at TIMESTAMP
                );

                INSERT INTO teachers
                    (id, user_id, employee_id, full_name, email, department)
                VALUES
                    (110, 100, 'EMP-110', 'Original Profile',
                     'shared@school.edu', 'Science');
            """)
            legacy.commit()
            legacy.close()

            init_db(path)
            init_db(path)

            db = get_connection(path)
            try:
                original = db.execute("""
                    SELECT user_id, employee_id, full_name, email, department
                    FROM teachers WHERE id = 110
                """).fetchone()

                self.assertEqual(original["user_id"], 100)
                self.assertEqual(original["employee_id"], "EMP-110")
                self.assertEqual(original["full_name"], "Original Profile")
                self.assertEqual(original["email"], "shared@school.edu")
                self.assertEqual(original["department"], "Science")

                created = db.execute("""
                    SELECT user_id, full_name, email
                    FROM teachers WHERE user_id = 101
                """).fetchone()

                self.assertIsNotNone(created)
                self.assertEqual(created["full_name"], "Unlinked Teacher")
                self.assertEqual(created["email"], "shared@school.edu")

                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
                    2
                )
            finally:
                db.close()
