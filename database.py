import sqlite3
from pathlib import Path


def get_connection(database_path):
    connection = sqlite3.connect(database_path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection
    except Exception:
        connection.close()
        raise


def _migrate_users_table(connection):
    existing_columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(users)").fetchall()
    }

    if not existing_columns:
        return

    optional_columns = {
        "full_name": "TEXT NOT NULL DEFAULT ''",
        "email": "TEXT COLLATE NOCASE",
        "username": "TEXT COLLATE NOCASE",
        "password_hash": "TEXT NOT NULL DEFAULT ''",
        "role": "TEXT NOT NULL DEFAULT 'Student'",
        "student_id": "INTEGER REFERENCES students(id) ON DELETE CASCADE",
        "created_at": "TIMESTAMP",
    }

    for column_name, column_def in optional_columns.items():
        if column_name not in existing_columns:
            connection.execute(
                f"ALTER TABLE users ADD COLUMN {column_name} {column_def}"
            )

    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_nocase
        ON users (email COLLATE NOCASE)
        WHERE email IS NOT NULL
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_nocase
        ON users (username COLLATE NOCASE)
        WHERE username IS NOT NULL
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_student_id
        ON users (student_id)
        WHERE student_id IS NOT NULL
    """)


def _backfill_teacher_profiles(connection):
    """Ensure every existing Teacher user account has a linked teachers row."""
    teacher_users = connection.execute("""
        SELECT users.id, users.full_name, users.email
        FROM users
        LEFT JOIN teachers ON teachers.user_id = users.id
        WHERE users.role = 'Teacher' AND teachers.id IS NULL
    """).fetchall()

    for user in teacher_users:
        existing_by_email = None
        if user["email"]:
            existing_by_email = connection.execute("""
                SELECT id FROM teachers
                WHERE email = ? COLLATE NOCASE AND user_id IS NULL
            """, (user["email"],)).fetchone()

        if existing_by_email:
            connection.execute(
                "UPDATE teachers SET user_id = ?, full_name = ? WHERE id = ?",
                (user["id"], user["full_name"], existing_by_email["id"])
            )
        else:
            connection.execute("""
                INSERT INTO teachers (user_id, full_name, email)
                VALUES (?, ?, ?)
            """, (user["id"], user["full_name"], user["email"]))


def _ensure_indexes(connection):
    # Upgrade legacy non-unique idx_attendance_student_date if present
    att_indexes = {
        row[1]: row[2]
        for row in connection.execute("PRAGMA index_list(attendance)").fetchall()
    }
    if att_indexes.get("idx_attendance_student_date") == 0:
        connection.execute("DROP INDEX IF EXISTS idx_attendance_student_date")

    connection.executescript("""
        CREATE INDEX IF NOT EXISTS idx_students_class_name
        ON students (class_name COLLATE NOCASE);

        CREATE INDEX IF NOT EXISTS idx_marks_student_id
        ON marks (student_id);

        CREATE INDEX IF NOT EXISTS idx_marks_subject_id
        ON marks (subject_id);

        CREATE INDEX IF NOT EXISTS idx_students_name_roll
        ON students (name COLLATE NOCASE, roll_number COLLATE NOCASE);

        CREATE INDEX IF NOT EXISTS idx_marks_created_at
        ON marks (created_at);

        CREATE UNIQUE INDEX IF NOT EXISTS idx_attendance_student_date
        ON attendance (student_id, attendance_date);

        CREATE UNIQUE INDEX IF NOT EXISTS idx_marks_student_subject_exam
        ON marks (student_id, subject_id, exam_name);

        CREATE INDEX IF NOT EXISTS idx_marks_student_created
        ON marks (student_id, created_at, id);

        CREATE INDEX IF NOT EXISTS idx_attendance_date
        ON attendance (attendance_date);

        CREATE INDEX IF NOT EXISTS idx_teachers_user_id
        ON teachers (user_id);

        CREATE INDEX IF NOT EXISTS idx_teacher_class_teacher
        ON teacher_class_assignments (teacher_id);

        CREATE INDEX IF NOT EXISTS idx_teacher_class_name
        ON teacher_class_assignments (class_name COLLATE NOCASE);

        CREATE INDEX IF NOT EXISTS idx_teacher_subject_teacher
        ON teacher_subject_assignments (teacher_id);

        CREATE INDEX IF NOT EXISTS idx_teacher_subject_subject
        ON teacher_subject_assignments (subject_id);
    """)


def init_db(database_path):
    Path(database_path).parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = get_connection(database_path)

    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                roll_number TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                class_name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_code TEXT UNIQUE NOT NULL,
                subject_name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS marks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                exam_name TEXT NOT NULL,
                marks_obtained REAL NOT NULL,
                max_marks REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id)
                    REFERENCES students(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_id)
                    REFERENCES subjects(id) ON DELETE CASCADE,
                CHECK (marks_obtained >= 0),
                CHECK (max_marks > 0),
                CHECK (marks_obtained <= max_marks),
                UNIQUE (student_id, subject_id, exam_name)
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                attendance_date DATE NOT NULL,
                status TEXT NOT NULL
                    CHECK (status IN ('Present', 'Absent', 'Late')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id)
                    REFERENCES students(id) ON DELETE CASCADE,
                UNIQUE (student_id, attendance_date)
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK (role IN ('Admin', 'Teacher', 'Student')),
                student_id INTEGER UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id)
                    REFERENCES students(id) ON DELETE CASCADE,
                CHECK (
                    (role = 'Student' AND student_id IS NOT NULL)
                    OR (role IN ('Admin', 'Teacher') AND student_id IS NULL)
                )
            );

            CREATE TABLE IF NOT EXISTS teachers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE,
                employee_id TEXT UNIQUE COLLATE NOCASE,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE COLLATE NOCASE,
                department TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS teacher_class_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                class_name TEXT NOT NULL COLLATE NOCASE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (teacher_id)
                    REFERENCES teachers(id) ON DELETE CASCADE,
                UNIQUE (teacher_id, class_name)
            );

            CREATE TABLE IF NOT EXISTS teacher_subject_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (teacher_id)
                    REFERENCES teachers(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_id)
                    REFERENCES subjects(id) ON DELETE CASCADE,
                UNIQUE (teacher_id, subject_id)
            );
        """)

        _migrate_users_table(connection)
        _backfill_teacher_profiles(connection)
        _ensure_indexes(connection)
        connection.commit()

    finally:
        connection.close()
