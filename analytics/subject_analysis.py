from database import get_connection


def get_subject_analysis(database_path, student_id=None):
    connection = get_connection(database_path)

    try:
        student_clause = "WHERE marks.student_id = ?" if student_id is not None else ""
        params = (student_id,) if student_id is not None else ()
        results = connection.execute(f"""
            SELECT
                subjects.id AS subject_id,
                subjects.subject_code,
                subjects.subject_name,
                COUNT(DISTINCT marks.student_id) AS student_count,
                COUNT(marks.id) AS exam_count,
                ROUND(AVG(
                    marks.marks_obtained * 100.0 / marks.max_marks
                ), 2) AS average_percentage,
                ROUND(MAX(
                    marks.marks_obtained * 100.0 / marks.max_marks
                ), 2) AS highest_percentage,
                ROUND(MIN(
                    marks.marks_obtained * 100.0 / marks.max_marks
                ), 2) AS lowest_percentage
            FROM subjects
            LEFT JOIN marks ON subjects.id = marks.subject_id
            {student_clause}
            GROUP BY subjects.id, subjects.subject_code,
                     subjects.subject_name
            ORDER BY average_percentage DESC,
                     subjects.subject_name COLLATE NOCASE
        """, params).fetchall()

        return results

    finally:
        connection.close()
