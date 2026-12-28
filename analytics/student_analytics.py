from analytics.grading import (
    calculate_grade,
    calculate_percentage,
    grade_badge_class,
    mark_highest_marks,
)
from database import get_connection


def get_student_dashboard_data(database_path, student_id):
    connection = get_connection(database_path)
    try:
        student = connection.execute("""
            SELECT id, roll_number, name, email, class_name, created_at
            FROM students
            WHERE id = ?
        """, (student_id,)).fetchone()

        if student is None:
            return None

        marks_rows = connection.execute("""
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
            WHERE marks.student_id = ?
            ORDER BY marks.created_at ASC, marks.id ASC
        """, (student_id,)).fetchall()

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

        # Subject-wise aggregation
        subj_map = {}
        for m in marks_list:
            key = m["subject_id"]
            if key not in subj_map:
                subj_map[key] = {
                    "subject_id": key,
                    "subject_code": m["subject_code"],
                    "subject_name": m["subject_name"],
                    "obtained_total": 0.0,
                    "max_total": 0.0,
                    "percentages": [],
                    "exam_count": 0,
                }
            if m["marks_obtained"] is not None:
                subj_map[key]["obtained_total"] += m["marks_obtained"]
            if m["max_marks"] is not None:
                subj_map[key]["max_total"] += m["max_marks"]
            if m["percentage"] is not None:
                subj_map[key]["percentages"].append(m["percentage"])
            subj_map[key]["exam_count"] += 1

        subject_summary = []
        for item in subj_map.values():
            pcts = item["percentages"]
            avg_pct = round(sum(pcts) / len(pcts), 2) if pcts else None
            grade = calculate_grade(avg_pct)
            subject_summary.append({
                "subject_id": item["subject_id"],
                "subject_code": item["subject_code"],
                "subject_name": item["subject_name"],
                "obtained_total": round(item["obtained_total"], 2),
                "max_total": round(item["max_total"], 2),
                "exam_count": item["exam_count"],
                "average_percentage": avg_pct,
                "highest_percentage": max(pcts) if pcts else None,
                "lowest_percentage": min(pcts) if pcts else None,
                "grade": grade,
                "grade_badge": grade_badge_class(grade),
            })
        mark_highest_marks(marks_list, group_key="subject_id")
        mark_highest_marks(subject_summary, value_key="average_percentage")

        subject_summary.sort(
            key=lambda s: (
                s["average_percentage"] is None,
                -(s["average_percentage"] or 0),
                s["subject_name"].lower(),
            )
        )

        # Exam-wise aggregation
        exam_map = {}
        for m in marks_list:
            key = m["exam_name"]
            if m["percentage"] is not None:
                exam_map.setdefault(key, []).append(m["percentage"])
            else:
                exam_map.setdefault(key, [])
        exam_summary = []
        for exam_name, pcts in exam_map.items():
            avg_pct = round(sum(pcts) / len(pcts), 2) if pcts else None
            grade = calculate_grade(avg_pct)
            exam_summary.append({
                "exam_name": exam_name,
                "subject_count": len(pcts),
                "average_percentage": avg_pct,
                "grade": grade,
                "grade_badge": grade_badge_class(grade),
            })

        # Progress trend by recorded date
        trend_rows = connection.execute("""
            SELECT
                DATE(created_at) AS recorded_date,
                COUNT(*) AS entry_count,
                ROUND(AVG((marks_obtained * 1.0 / max_marks) * 100.0), 2)
                    AS average_percentage
            FROM marks
            WHERE student_id = ? AND DATE(created_at) IS NOT NULL
              AND max_marks > 0 AND marks_obtained BETWEEN 0 AND max_marks
            GROUP BY DATE(created_at)
            ORDER BY recorded_date ASC
        """, (student_id,)).fetchall()
        progress_trend = [dict(r) for r in trend_rows]

        # Improvement indicator (real delta only when >= 2 dates exist)
        improvement = None
        if len(progress_trend) >= 2:
            latest = progress_trend[-1]["average_percentage"]
            previous = progress_trend[-2]["average_percentage"]
            delta = round(latest - previous, 2)
            improvement = {
                "delta": delta,
                "latest": latest,
                "previous": previous,
                "latest_date": progress_trend[-1]["recorded_date"],
                "previous_date": progress_trend[-2]["recorded_date"],
                "direction": (
                    "up" if delta > 0 else ("down" if delta < 0 else "flat")
                ),
            }

        highest_subject = subject_summary[0] if subject_summary else None
        lowest_subject = subject_summary[-1] if subject_summary else None

        valid_pcts = [m["percentage"] for m in marks_list if m["percentage"] is not None]
        overall_avg = (
            round(sum(valid_pcts) / len(valid_pcts), 2)
            if valid_pcts
            else None
        )
        overall_grade = calculate_grade(overall_avg)

        # Attendance
        att_rows = connection.execute("""
            SELECT id, attendance_date, status, created_at
            FROM attendance
            WHERE student_id = ?
            ORDER BY attendance_date DESC, id DESC
        """, (student_id,)).fetchall()

        att_counts = {"Present": 0, "Absent": 0, "Late": 0}
        for r in att_rows:
            if r["status"] in att_counts:
                att_counts[r["status"]] += 1

        working_days = len(att_rows)
        att_pct = (
            round(att_counts["Present"] * 100.0 / working_days, 2)
            if working_days > 0
            else None
        )

        chart_data = {
            "subjectPerformance": {
                "labels": [
                    f"{s['subject_name']} ({s['subject_code']})"
                    for s in subject_summary
                ],
                "values": [s["average_percentage"] for s in subject_summary],
            },
            "examPerformance": {
                "labels": [e["exam_name"] for e in exam_summary],
                "values": [e["average_percentage"] for e in exam_summary],
            },
            "attendanceDistribution": {
                "labels": ["Present", "Absent", "Late"],
                "values": [
                    att_counts["Present"],
                    att_counts["Absent"],
                    att_counts["Late"],
                ],
                "total": working_days,
            },
            "progressTrend": {
                "labels": [t["recorded_date"] for t in progress_trend],
                "values": [t["average_percentage"] for t in progress_trend],
                "counts": [t["entry_count"] for t in progress_trend],
                "supported": len(progress_trend) >= 2,
            },
        }

        return {
            "student": dict(student),
            "summary": {
                "total_subjects": len(subject_summary),
                "total_exams": len(marks_list),
                "average_percentage": overall_avg,
                "overall_grade": overall_grade,
                "overall_grade_badge": grade_badge_class(overall_grade),
                "attendance_percentage": att_pct,
            },
            "marks": list(reversed(marks_list)),
            "subject_summary": subject_summary,
            "exam_summary": exam_summary,
            "highest_subject": highest_subject,
            "lowest_subject": lowest_subject,
            "improvement": improvement,
            "progress_trend": progress_trend,
            "attendance_records": [dict(r) for r in att_rows],
            "attendance_summary": {
                "total": working_days,
                "present": att_counts["Present"],
                "absent": att_counts["Absent"],
                "late": att_counts["Late"],
                "percentage": att_pct,
            },
            "chart_data": chart_data,
        }
    finally:
        connection.close()
