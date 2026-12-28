def class_record_coverage(connection, classes=None, subject_ids=None):
    """Return record coverage for classes and subjects already authorized by the caller."""
    where, params = [], []
    if classes is not None:
        if not classes:
            return []
        where.append("students.class_name COLLATE NOCASE IN (" + ",".join("?" for _ in classes) + ")")
        params.extend(classes)
    mark_where, mark_params = "", []
    if subject_ids is not None:
        if subject_ids:
            mark_where = "WHERE subject_id IN (" + ",".join("?" for _ in subject_ids) + ")"
            mark_params.extend(subject_ids)
        else:
            mark_where = "WHERE 1=0"
    rows = connection.execute(f"""
        WITH marks_coverage AS (
            SELECT student_id, COUNT(*) AS entries FROM marks {mark_where} GROUP BY student_id
        ), attendance_coverage AS (
            SELECT student_id, COUNT(*) AS days FROM attendance GROUP BY student_id
        )
        SELECT MIN(students.class_name) AS class_name, COUNT(*) AS student_count,
            SUM(CASE WHEN mc.entries > 0 THEN 1 ELSE 0 END) AS with_marks,
            SUM(CASE WHEN ac.days > 0 THEN 1 ELSE 0 END) AS with_attendance,
            SUM(CASE WHEN mc.entries > 0 AND ac.days > 0 THEN 1 ELSE 0 END) AS with_both
        FROM students
        LEFT JOIN marks_coverage mc ON mc.student_id = students.id
        LEFT JOIN attendance_coverage ac ON ac.student_id = students.id
        {"WHERE " + " AND ".join(where) if where else ""}
        GROUP BY students.class_name COLLATE NOCASE
        ORDER BY class_name COLLATE NOCASE
    """, [*mark_params, *params]).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        total = item["student_count"]
        item["without_marks"] = total - item["with_marks"]
        item["without_attendance"] = total - item["with_attendance"]
        item["complete_rate"] = round(item["with_both"] * 100 / total, 2)
        result.append(item)
    return result
