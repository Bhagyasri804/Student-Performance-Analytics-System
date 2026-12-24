from analytics.grading import (
    ATTENTION_THRESHOLD,
    PASS_THRESHOLD,
    calculate_grade,
    grade_badge_class,
)
from auth_utils import get_teacher_assigned_classes, get_teacher_assigned_subject_ids
from database import get_connection


def _in_clause(values):
    return ",".join("?" for _ in values)


def get_teacher_dashboard_data(database_path, teacher_id):
    connection = get_connection(database_path)
    try:
        teacher = connection.execute("""
            SELECT id, employee_id, full_name, email, department
            FROM teachers
            WHERE id = ?
        """, (teacher_id,)).fetchone()

        if teacher is None:
            return None

        classes = get_teacher_assigned_classes(connection, teacher_id)
        subject_ids = get_teacher_assigned_subject_ids(connection, teacher_id)

        assigned_subjects = []
        if subject_ids:
            ph = _in_clause(subject_ids)
            assigned_subjects = [dict(r) for r in connection.execute(f"""
                SELECT id, subject_code, subject_name
                FROM subjects
                WHERE id IN ({ph})
                ORDER BY subject_name COLLATE NOCASE
            """, subject_ids).fetchall()]

        if not classes:
            assigned_students_count = 0
            attendance_summary = {
                "total": 0, "present": 0, "absent": 0, "late": 0,
                "present_rate": None,
            }
            class_performance = []
        else:
            c_ph = _in_clause(classes)
            assigned_students_count = connection.execute(f"""
                SELECT COUNT(*)
                FROM students
                WHERE class_name COLLATE NOCASE IN ({c_ph})
            """, classes).fetchone()[0]

            att_rows = connection.execute(f"""
                SELECT attendance.status, COUNT(*) AS cnt
                FROM attendance
                JOIN students ON students.id = attendance.student_id
                WHERE students.class_name COLLATE NOCASE IN ({c_ph})
                GROUP BY attendance.status
            """, classes).fetchall()
            att_counts = {"Present": 0, "Absent": 0, "Late": 0}
            for row in att_rows:
                if row["status"] in att_counts:
                    att_counts[row["status"]] = row["cnt"]
            att_total = sum(att_counts.values())
            attendance_summary = {
                "total": att_total,
                "present": att_counts["Present"],
                "absent": att_counts["Absent"],
                "late": att_counts["Late"],
                "present_rate": (
                    round(att_counts["Present"] * 100.0 / att_total, 2)
                    if att_total > 0
                    else None
                ),
            }

            if subject_ids:
                s_ph = _in_clause(subject_ids)
                cp_rows = connection.execute(f"""
                    SELECT
                        students.class_name,
                        COUNT(DISTINCT students.id) AS student_count,
                        COUNT(marks.id) AS exam_count,
                        ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                            AS average_percentage
                    FROM students
                    LEFT JOIN marks
                      ON marks.student_id = students.id
                     AND marks.subject_id IN ({s_ph})
                    WHERE students.class_name COLLATE NOCASE IN ({c_ph})
                    GROUP BY students.class_name
                    ORDER BY average_percentage DESC, students.class_name COLLATE NOCASE
                """, [*subject_ids, *classes]).fetchall()
            else:
                cp_rows = connection.execute(f"""
                    SELECT
                        class_name,
                        COUNT(*) AS student_count,
                        0 AS exam_count,
                        NULL AS average_percentage
                    FROM students
                    WHERE class_name COLLATE NOCASE IN ({c_ph})
                    GROUP BY class_name
                    ORDER BY class_name COLLATE NOCASE
                """, classes).fetchall()

            class_performance = []
            for row in cp_rows:
                item = dict(row)
                item["grade"] = calculate_grade(item["average_percentage"])
                class_performance.append(item)

        # Marks & student analytics require BOTH assigned classes AND assigned subjects
        marks_count = 0
        avg_performance = None
        pass_rate = None
        subject_performance = []
        top_students = []
        attention_students = []
        student_comparison = []

        if classes and subject_ids:
            c_ph = _in_clause(classes)
            s_ph = _in_clause(subject_ids)
            scope_params = [*classes, *subject_ids]

            overall = connection.execute(f"""
                SELECT
                    COUNT(marks.id) AS marks_count,
                    ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                        AS average_percentage,
                    SUM(
                        CASE WHEN (marks.marks_obtained * 100.0 / marks.max_marks) >= ?
                             THEN 1 ELSE 0 END
                    ) AS pass_entries
                FROM marks
                JOIN students ON students.id = marks.student_id
                WHERE students.class_name COLLATE NOCASE IN ({c_ph})
                  AND marks.subject_id IN ({s_ph})
            """, [PASS_THRESHOLD, *scope_params]).fetchone()

            marks_count = overall["marks_count"] or 0
            avg_performance = overall["average_percentage"]
            if marks_count > 0:
                pass_rate = round(
                    (overall["pass_entries"] or 0) * 100.0 / marks_count, 2
                )

            sp_rows = connection.execute(f"""
                SELECT
                    subjects.id AS subject_id,
                    subjects.subject_code,
                    subjects.subject_name,
                    COUNT(DISTINCT marks.student_id) AS student_count,
                    COUNT(marks.id) AS exam_count,
                    ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                        AS average_percentage,
                    ROUND(MAX(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                        AS highest_percentage,
                    ROUND(MIN(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                        AS lowest_percentage
                FROM subjects
                LEFT JOIN (
                    SELECT marks.*
                    FROM marks
                    JOIN students ON students.id = marks.student_id
                    WHERE students.class_name COLLATE NOCASE IN ({c_ph})
                ) AS marks ON marks.subject_id = subjects.id
                WHERE subjects.id IN ({s_ph})
                GROUP BY subjects.id, subjects.subject_code, subjects.subject_name
                ORDER BY average_percentage DESC, subjects.subject_name COLLATE NOCASE
            """, scope_params).fetchall()

            subject_performance = [dict(r) for r in sp_rows]

            stu_rows = connection.execute(f"""
                SELECT
                    students.id AS student_id,
                    students.roll_number,
                    students.name,
                    students.class_name,
                    COUNT(marks.id) AS marks_count,
                    ROUND(AVG(marks.marks_obtained * 100.0 / marks.max_marks), 2)
                        AS average_percentage
                FROM students
                JOIN marks ON marks.student_id = students.id
                WHERE students.class_name COLLATE NOCASE IN ({c_ph})
                  AND marks.subject_id IN ({s_ph})
                GROUP BY students.id, students.roll_number,
                         students.name, students.class_name
                ORDER BY average_percentage DESC, students.name COLLATE NOCASE
            """, scope_params).fetchall()

            all_ranked = []
            for row in stu_rows:
                item = dict(row)
                item["grade"] = calculate_grade(item["average_percentage"])
                item["grade_badge"] = grade_badge_class(item["grade"])
                all_ranked.append(item)

            top_students = all_ranked[:5]
            attention_students = sorted(
                [s for s in all_ranked if s["average_percentage"] < ATTENTION_THRESHOLD],
                key=lambda s: (s["average_percentage"], s["name"].lower())
            )[:10]
            student_comparison = all_ranked[:10]

        graded_subjects = [
            s for s in subject_performance
            if s["average_percentage"] is not None
        ]
        graded_classes = [
            c for c in class_performance
            if c["average_percentage"] is not None
        ]

        chart_data = {
            "subjectPerformance": {
                "labels": [
                    f"{s['subject_name']} ({s['subject_code']})"
                    for s in graded_subjects
                ],
                "values": [s["average_percentage"] for s in graded_subjects],
            },
            "classPerformance": {
                "labels": [c["class_name"] for c in graded_classes],
                "values": [c["average_percentage"] for c in graded_classes],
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
            "studentComparison": {
                "labels": [s["name"] for s in student_comparison],
                "values": [s["average_percentage"] for s in student_comparison],
            },
        }

        return {
            "teacher": dict(teacher),
            "classes": classes,
            "subjects": assigned_subjects,
            "summary": {
                "assigned_students": assigned_students_count,
                "assigned_classes": len(classes),
                "assigned_subjects": len(assigned_subjects),
                "marks_entries": marks_count,
                "attendance_records": attendance_summary["total"],
                "average_performance": avg_performance,
                "pass_rate": pass_rate,
            },
            "class_performance": class_performance,
            "subject_performance": subject_performance,
            "attendance_summary": attendance_summary,
            "top_students": top_students,
            "attention_students": attention_students,
            "attention_threshold": ATTENTION_THRESHOLD,
            "chart_data": chart_data,
        }
    finally:
        connection.close()
