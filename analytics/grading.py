PASS_THRESHOLD = 40.0
ATTENTION_THRESHOLD = 50.0

GRADE_BANDS = (
    ("A+", 90, "90% – 100%"),
    ("A", 80, "80% – 89.99%"),
    ("B+", 70, "70% – 79.99%"),
    ("B", 60, "60% – 69.99%"),
    ("C", 50, "50% – 59.99%"),
    ("D", 40, "40% – 49.99%"),
    ("F", None, "Below 40%"),
)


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
    for grade, min_score, _label in GRADE_BANDS:
        if min_score is None or percentage >= min_score:
            return grade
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


def get_grade_legend():
    items = [
        {
            "grade": grade,
            "range": label,
            "badge_class": grade_badge_class(grade),
        }
        for grade, _min_score, label in GRADE_BANDS
    ]
    items.append({
        "grade": "N/A",
        "range": "No marks",
        "badge_class": grade_badge_class("N/A"),
    })
    return items
