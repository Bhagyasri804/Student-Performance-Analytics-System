from analytics.grading import (
    ATTENTION_THRESHOLD,
    PASS_THRESHOLD,
    calculate_grade,
    calculate_percentage,
    grade_badge_class,
    mark_highest_marks,
)
from analytics.subject_analysis import get_subject_analysis
from analytics.student_subject_summary import summarize_subject_marks
from analytics.exam_summary import summarize_exams
from database import get_connection


def get_summary_counts(connection):
    return {
        "total_students": connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0],
        "total_subjects": connection.execute(
            "SELECT COUNT(*) FROM subjects"
        ).fetchone()[0],
        "total_teachers": connection.execute(
            "SELECT COUNT(*) FROM teachers"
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


def get_class_performance(connection):
    rows = connection.execute("""
        SELECT
            students.class_name,
            COUNT(DISTINCT students.id) AS student_count,
            COUNT(marks.id) AS exam_count,
            ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                AS average_percentage,
            SUM(
                CASE
                    WHEN marks.id IS NOT NULL
                     AND (marks.marks_obtained * 100.0 / marks.max_marks) >= ?
                    THEN 1 ELSE 0
                END
            ) AS pass_entries
        FROM students
        LEFT JOIN marks ON marks.student_id = students.id
        GROUP BY students.class_name
        ORDER BY average_percentage DESC, students.class_name COLLATE NOCASE
    """, (PASS_THRESHOLD,)).fetchall()

    results = []
    for row in rows:
        item = dict(row)
        exam_count = item["exam_count"] or 0
        pass_entries = item["pass_entries"] or 0
        item["pass_rate"] = (
            round(pass_entries * 100.0 / exam_count, 2)
            if exam_count > 0
            else None
        )
        item["grade"] = calculate_grade(item["average_percentage"])
        results.append(item)
    return results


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
        "overall_grade": calculate_grade(row["average_percentage"]),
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

    results = []
    for row in rows:
        item = dict(row)
        item["grade"] = calculate_grade(item["average_percentage"])
        item["grade_badge"] = grade_badge_class(item["grade"])
        results.append(item)
    return results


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

    results = []
    for row in rows:
        item = dict(row)
        item["grade"] = calculate_grade(item["average_percentage"])
        item["grade_badge"] = grade_badge_class(item["grade"])
        results.append(item)
    return results


def get_attendance_vs_marks(connection, classes=None, subject_ids=None):
    where_clauses = []
    params = []

    if classes is not None:
        if not classes:
            return []
        placeholders = ",".join("?" for _ in classes)
        where_clauses.append(
            f"students.class_name COLLATE NOCASE IN ({placeholders})"
        )
        params.extend(classes)

    marks_filter = ""
    if subject_ids is not None:
        if not subject_ids:
            marks_filter = " AND 1 = 0"
        else:
            placeholders = ",".join("?" for _ in subject_ids)
            marks_filter = f" AND marks.subject_id IN ({placeholders})"
            params.extend(subject_ids)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    rows = connection.execute(f"""
        SELECT
            students.id AS student_id,
            students.roll_number,
            students.name,
            students.class_name,
            (
                SELECT ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                FROM marks
                WHERE marks.student_id = students.id {marks_filter}
            ) AS average_percentage,
            (
                SELECT COUNT(*) FROM attendance
                WHERE attendance.student_id = students.id
            ) AS total_days,
            (
                SELECT SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END)
                FROM attendance
                WHERE attendance.student_id = students.id
            ) AS present_days
        FROM students
        {where_sql}
        ORDER BY students.name COLLATE NOCASE
    """, params).fetchall()

    results = []
    for row in rows:
        total_days = row["total_days"] or 0
        present_days = row["present_days"] or 0
        att_rate = (
            round(present_days * 100.0 / total_days, 2)
            if total_days > 0
            else None
        )
        if row["average_percentage"] is not None or total_days > 0:
            results.append({
                "student_id": row["student_id"],
                "roll_number": row["roll_number"],
                "name": row["name"],
                "class_name": row["class_name"],
                "average_percentage": row["average_percentage"],
                "grade": calculate_grade(row["average_percentage"]),
                "attendance_rate": att_rate,
                "total_days": total_days,
            })
    return results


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
                'Teacher' AS category,
                id AS item_id,
                full_name AS title,
                COALESCE(department, 'Faculty member') AS detail,
                created_at AS recorded_at
            FROM teachers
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


def get_student_detail_analytics(database_path, student_id, subject_ids=None):
    connection = get_connection(database_path)
    try:
        student = connection.execute("""
            SELECT id, roll_number, name, email, class_name, created_at
            FROM students
            WHERE id = ?
        """, (student_id,)).fetchone()

        if student is None:
            return None

        marks_params = [student_id]
        subject_clause = ""
        if subject_ids is not None:
            if not subject_ids:
                subject_clause = " AND 1 = 0"
            else:
                placeholders = ",".join("?" for _ in subject_ids)
                subject_clause = f" AND marks.subject_id IN ({placeholders})"
                marks_params.extend(subject_ids)

        marks_rows = connection.execute(f"""
            SELECT
                marks.id,
                marks.subject_id,
                subjects.subject_code,
                subjects.subject_name,
                marks.exam_name,
                marks.marks_obtained,
                marks.max_marks,
                marks.created_at
            FROM marks
            JOIN subjects ON subjects.id = marks.subject_id
            WHERE marks.student_id = ? {subject_clause}
            ORDER BY subjects.subject_name COLLATE NOCASE,
                     marks.created_at DESC,
                     marks.exam_name COLLATE NOCASE
        """, marks_params).fetchall()

        marks_list = []
        for row in marks_rows:
            pct = calculate_percentage(row["marks_obtained"], row["max_marks"])
            grade = calculate_grade(pct)
            marks_list.append({
                "id": row["id"],
                "subject_id": row["subject_id"],
                "subject_code": row["subject_code"],
                "subject_name": row["subject_name"],
                "exam_name": row["exam_name"],
                "marks_obtained": row["marks_obtained"],
                "max_marks": row["max_marks"],
                "percentage": pct,
                "grade": grade,
                "grade_badge": grade_badge_class(grade),
                "created_at": row["created_at"],
            })

        att_rows = connection.execute("""
            SELECT id, attendance_date, status, created_at
            FROM attendance
            WHERE student_id = ?
            ORDER BY attendance_date DESC, id DESC
        """, (student_id,)).fetchall()

        att_counts = {"Present": 0, "Absent": 0, "Late": 0}
        for row in att_rows:
            if row["status"] in att_counts:
                att_counts[row["status"]] += 1

        total_days = len(att_rows)
        att_rate = (
            round(att_counts["Present"] * 100.0 / total_days, 2)
            if total_days > 0
            else None
        )

        valid_pcts = [m["percentage"] for m in marks_list if m["percentage"] is not None]
        overall_avg = (
            round(sum(valid_pcts) / len(valid_pcts), 2)
            if valid_pcts
            else None
        )
        overall_grade = calculate_grade(overall_avg)

        mark_highest_marks(marks_list, group_key="subject_id")

        return {
            "student": dict(student),
            "marks": marks_list,
            "subject_breakdown": summarize_subject_marks(marks_list),
            "exam_breakdown": summarize_exams(marks_list),
            "average_percentage": overall_avg,
            "overall_grade": overall_grade,
            "overall_grade_badge": grade_badge_class(overall_grade),
            "attendance_records": [dict(r) for r in att_rows],
            "attendance_summary": {
                "total": total_days,
                "present": att_counts["Present"],
                "absent": att_counts["Absent"],
                "late": att_counts["Late"],
                "percentage": att_rate,
            },
        }
    finally:
        connection.close()


def get_subject_detail_analytics(
    database_path,
    subject_id,
    classes=None
):
    connection = get_connection(database_path)
    try:
        subject = connection.execute("""
            SELECT id, subject_code, subject_name, created_at
            FROM subjects
            WHERE id = ?
        """, (subject_id,)).fetchone()
        if subject is None:
            return None

        params = [subject_id]
        class_clause = ""
        if classes is not None:
            if not classes:
                class_clause = " AND 1 = 0"
            else:
                placeholders = ",".join("?" for _ in classes)
                class_clause = (
                    f" AND students.class_name COLLATE NOCASE IN ({placeholders})"
                )
                params.extend(classes)

        rows = connection.execute(f"""
            SELECT
                marks.id,
                students.id AS student_id,
                students.roll_number,
                students.name AS student_name,
                students.class_name,
                marks.exam_name,
                marks.marks_obtained,
                marks.max_marks,
                marks.created_at
            FROM marks
            JOIN students ON students.id = marks.student_id
            WHERE marks.subject_id = ? {class_clause}
            ORDER BY students.name COLLATE NOCASE, marks.exam_name COLLATE NOCASE
        """, params).fetchall()

        marks_list = []
        for row in rows:
            pct = calculate_percentage(row["marks_obtained"], row["max_marks"])
            grade = calculate_grade(pct)
            marks_list.append({
                "id": row["id"],
                "student_id": row["student_id"],
                "roll_number": row["roll_number"],
                "student_name": row["student_name"],
                "class_name": row["class_name"],
                "exam_name": row["exam_name"],
                "marks_obtained": row["marks_obtained"],
                "max_marks": row["max_marks"],
                "percentage": pct,
                "grade": grade,
                "grade_badge": grade_badge_class(grade),
                "created_at": row["created_at"],
            })

        valid_pcts = [m["percentage"] for m in marks_list if m["percentage"] is not None]
        avg_pct = (
            round(sum(valid_pcts) / len(valid_pcts), 2)
            if valid_pcts
            else None
        )
        highest = max(valid_pcts, default=None)
        lowest = min(valid_pcts, default=None)

        mark_highest_marks(marks_list, group_key="exam_name")

        return {
            "subject": dict(subject),
            "marks": marks_list,
            "student_count": len({m["student_id"] for m in marks_list}),
            "exam_count": len(marks_list),
            "average_percentage": avg_pct,
            "highest_percentage": highest,
            "lowest_percentage": lowest,
            "grade": calculate_grade(avg_pct),
        }
    finally:
        connection.close()


def get_admin_dashboard_data(database_path):
    subject_rows = [dict(row) for row in get_subject_analysis(database_path)]

    connection = get_connection(database_path)
    try:
        summary = get_summary_counts(connection)
        class_distribution = get_class_distribution(connection)
        class_performance = get_class_performance(connection)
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
        "class_performance": class_performance,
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
