PASS_THRESHOLD = 40.0
ATTENTION_THRESHOLD = 50.0


def calculate_percentage(marks_obtained, max_marks):
    if max_marks is None or max_marks <= 0 or marks_obtained is None:
        return None
    return round(marks_obtained * 100.0 / max_marks, 2)


def format_percentage(percentage):
    if percentage is None:
        return "—"
    return f"{percentage:.2f}%"


def calculate_grade(percentage):
    if percentage is None:
        return "N/A"
    if percentage >= 90:
        return "A+"
    if percentage >= 80:
        return "A"
    if percentage >= 70:
        return "B+"
    if percentage >= 60:
        return "B"
    if percentage >= 50:
        return "C"
    if percentage >= 40:
        return "D"
    return "F"


def grade_badge_class(grade):
    mapping = {
        "A+": "text-bg-success",
        "A": "text-bg-success",
        "B+": "text-bg-primary",
        "B": "text-bg-info",
        "C": "text-bg-warning text-dark",
        "D": "text-bg-warning text-dark",
        "F": "text-bg-danger",
    }
    return mapping.get(grade, "text-bg-secondary")
