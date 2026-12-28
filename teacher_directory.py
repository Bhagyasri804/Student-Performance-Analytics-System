from collections import defaultdict

ASSIGNMENT_OPTIONS = (
    ("ready", "Classes and subjects assigned"),
    ("no_classes", "No assigned classes"),
    ("no_subjects", "No assigned subjects"),
)

def assignment_status(item):
    return {
        "ready": bool(item["class_count"] and item["subject_count"]),
        "no_classes": not item["class_count"],
        "no_subjects": not item["subject_count"],
    }

def attach_assignments(connection, rows):
    teachers = {row["id"]: dict(row) for row in rows}
    if not teachers:
        return []
    classes, subjects = defaultdict(list), defaultdict(list)
    for row in connection.execute(
        "SELECT teacher_id, class_name FROM teacher_class_assignments ORDER BY class_name COLLATE NOCASE"
    ):
        if row["teacher_id"] in teachers:
            classes[row["teacher_id"]].append(row["class_name"])
    for row in connection.execute("""
        SELECT tsa.teacher_id, subjects.subject_code, subjects.subject_name
        FROM teacher_subject_assignments tsa
        JOIN subjects ON subjects.id = tsa.subject_id
        ORDER BY subjects.subject_name COLLATE NOCASE, subjects.subject_code COLLATE NOCASE
    """):
        if row["teacher_id"] in teachers:
            subjects[row["teacher_id"]].append({"subject_code": row["subject_code"], "subject_name": row["subject_name"]})
    for teacher_id, teacher in teachers.items():
        teacher["classes"] = classes[teacher_id]
        teacher["subjects"] = subjects[teacher_id]
    return list(teachers.values())
