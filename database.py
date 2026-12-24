import sqlite3
from pathlib import Path


def get_connection(database_path):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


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
        """)

        _migrate_users_table(connection)
        connection.commit()

    finally:
        connection.close()
