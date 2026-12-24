from analytics.subject_analysis import get_subject_analysis
from database import get_connection

ATTENTION_THRESHOLD = 50.0
PASS_THRESHOLD = 40.0


def get_summary_counts(connection):
    return {
        "total_students": connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0],
        "total_subjects": connection.execute(
            "SELECT COUNT(*) FROM subjects"
        ).fetchone()[0],
        "total_teachers": connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'Teacher'"
        ).fetchone()[0],
        "total_marks": connection.execute(
            "SELECT COUNT(*) FROM marks"
        ).fetchone()[0],
        "total_attendance": connection.execute(
            "SELECT COUNT(*) FROM attendance"
        ).fetchone()[0],
    }


def get_class_distribution(connection):
    rows = connection.execute("""
        SELECT class_name,
               COUNT(*) AS student_count
        FROM students
        GROUP BY class_name
        ORDER BY student_count DESC, class_name COLLATE NOCASE
    """).fetchall()

    return [dict(row) for row in rows]


def get_overall_performance(connection):
    row = connection.execute("""
        SELECT
            COUNT(*) AS total_entries,
            COUNT(DISTINCT student_id) AS graded_students,
            ROUND(AVG(marks_obtained * 100.0 / max_marks), 2)
                AS average_percentage,
            ROUND(MAX(marks_obtained * 100.0 / max_marks), 2)
                AS highest_percentage,
            ROUND(MIN(marks_obtained * 100.0 / max_marks), 2)
                AS lowest_percentage,
            SUM(
                CASE
                    WHEN (marks_obtained * 100.0 / max_marks) >= ?
                    THEN 1 ELSE 0
                END
            ) AS pass_entries
        FROM marks
    """, (PASS_THRESHOLD,)).fetchone()

    total_entries = row["total_entries"] or 0
    pass_entries = row["pass_entries"] or 0
    pass_rate = (
        round(pass_entries * 100.0 / total_entries, 2)
        if total_entries > 0
        else None
    )

    return {
        "total_entries": total_entries,
        "graded_students": row["graded_students"] or 0,
        "average_percentage": row["average_percentage"],
        "highest_percentage": row["highest_percentage"],
        "lowest_percentage": row["lowest_percentage"],
        "pass_rate": pass_rate,
        "pass_threshold": PASS_THRESHOLD,
    }


def get_performance_trend(connection):
    rows = connection.execute("""
        SELECT
            DATE(created_at) AS recorded_date,
            COUNT(*) AS entry_count,
            ROUND(AVG(marks_obtained * 100.0 / max_marks), 2)
                AS average_percentage
        FROM marks
        WHERE created_at IS NOT NULL
        GROUP BY DATE(created_at)
        ORDER BY recorded_date ASC
    """).fetchall()

    return [dict(row) for row in rows]


def get_attendance_summary(connection):
    rows = connection.execute("""
        SELECT status, COUNT(*) AS status_count
        FROM attendance
        GROUP BY status
    """).fetchall()

    counts = {"Present": 0, "Absent": 0, "Late": 0}
    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] = row["status_count"]

    total = sum(counts.values())
    present_rate = (
        round(counts["Present"] * 100.0 / total, 2)
        if total > 0
        else None
    )

    return {
        "total": total,
        "present": counts["Present"],
        "absent": counts["Absent"],
        "late": counts["Late"],
        "present_rate": present_rate,
    }


def get_top_students(connection, limit=5):
    rows = connection.execute("""
        SELECT
            students.id AS student_id,
            students.roll_number,
            students.name,
            students.class_name,
            COUNT(marks.id) AS marks_count,
            COUNT(DISTINCT marks.subject_id) AS subject_count,
            ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                AS average_percentage
        FROM students
        JOIN marks ON marks.student_id = students.id
        GROUP BY students.id, students.roll_number,
                 students.name, students.class_name
        ORDER BY average_percentage DESC,
                 marks_count DESC,
                 students.name COLLATE NOCASE
        LIMIT ?
    """, (limit,)).fetchall()

    return [dict(row) for row in rows]


def get_students_needing_attention(
    connection,
    threshold=ATTENTION_THRESHOLD,
    limit=10
):
    rows = connection.execute("""
        SELECT
            students.id AS student_id,
            students.roll_number,
            students.name,
            students.class_name,
            COUNT(marks.id) AS marks_count,
            COUNT(DISTINCT marks.subject_id) AS subject_count,
            ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                AS average_percentage
        FROM students
        JOIN marks ON marks.student_id = students.id
        GROUP BY students.id, students.roll_number,
                 students.name, students.class_name
        HAVING average_percentage < ?
        ORDER BY average_percentage ASC,
                 students.name COLLATE NOCASE
        LIMIT ?
    """, (threshold, limit)).fetchall()

    return [dict(row) for row in rows]


def get_recent_activity(connection, limit=10):
    rows = connection.execute("""
        SELECT category, item_id, title, detail, recorded_at
        FROM (
            SELECT
                'Student' AS category,
                id AS item_id,
                name AS title,
                'Roll ' || roll_number || ' · Class ' || class_name AS detail,
                created_at AS recorded_at
            FROM students
            WHERE created_at IS NOT NULL

            UNION ALL

            SELECT
                'Subject' AS category,
                id AS item_id,
                subject_name AS title,
                'Code ' || subject_code AS detail,
                created_at AS recorded_at
            FROM subjects
            WHERE created_at IS NOT NULL

            UNION ALL

            SELECT
                'Marks' AS category,
                marks.id AS item_id,
                students.name || ' — ' || subjects.subject_code AS title,
                marks.exam_name || ' · ' ||
                marks.marks_obtained || '/' || marks.max_marks AS detail,
                marks.created_at AS recorded_at
            FROM marks
            JOIN students ON students.id = marks.student_id
            JOIN subjects ON subjects.id = marks.subject_id
            WHERE marks.created_at IS NOT NULL

            UNION ALL

            SELECT
                'User' AS category,
                id AS item_id,
                full_name AS title,
                role || ' account registered' AS detail,
                created_at AS recorded_at
            FROM users
            WHERE created_at IS NOT NULL

            UNION ALL

            SELECT
                'Attendance' AS category,
                attendance.id AS item_id,
                students.name AS title,
                attendance.status || ' · ' || attendance.attendance_date
                    AS detail,
                attendance.created_at AS recorded_at
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            WHERE attendance.created_at IS NOT NULL
        )
        ORDER BY recorded_at DESC, item_id DESC
        LIMIT ?
    """, (limit,)).fetchall()

    return [dict(row) for row in rows]


def get_admin_dashboard_data(database_path):
    subject_rows = [dict(row) for row in get_subject_analysis(database_path)]

    connection = get_connection(database_path)
    try:
        summary = get_summary_counts(connection)
        class_distribution = get_class_distribution(connection)
        overall_performance = get_overall_performance(connection)
        performance_trend = get_performance_trend(connection)
        attendance_summary = get_attendance_summary(connection)
        top_students = get_top_students(connection, limit=5)
        attention_students = get_students_needing_attention(
            connection,
            threshold=ATTENTION_THRESHOLD,
            limit=10
        )
        recent_activity = get_recent_activity(connection, limit=10)
    finally:
        connection.close()

    graded_subjects = [
        row for row in subject_rows
        if row["average_percentage"] is not None
    ]

    chart_data = {
        "classDistribution": {
            "labels": [row["class_name"] for row in class_distribution],
            "values": [row["student_count"] for row in class_distribution],
        },
        "subjectPerformance": {
            "labels": [
                f"{row['subject_name']} ({row['subject_code']})"
                for row in graded_subjects
            ],
            "values": [row["average_percentage"] for row in graded_subjects],
        },
        "attendanceDistribution": {
            "labels": ["Present", "Absent", "Late"],
            "values": [
                attendance_summary["present"],
                attendance_summary["absent"],
                attendance_summary["late"],
            ],
            "total": attendance_summary["total"],
        },
        "performanceTrend": {
            "labels": [row["recorded_date"] for row in performance_trend],
            "values": [row["average_percentage"] for row in performance_trend],
            "counts": [row["entry_count"] for row in performance_trend],
            "supported": len(performance_trend) >= 2,
        },
    }

    return {
        "summary": summary,
        "class_distribution": class_distribution,
        "subject_performance": subject_rows,
        "overall_performance": overall_performance,
        "performance_trend": performance_trend,
        "attendance_summary": attendance_summary,
        "top_students": top_students,
        "attention_students": attention_students,
        "attention_threshold": ATTENTION_THRESHOLD,
        "recent_activity": recent_activity,
        "chart_data": chart_data,
    }
