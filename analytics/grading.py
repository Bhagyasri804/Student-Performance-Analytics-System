import math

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
    if not math.isfinite(marks_obtained) or not math.isfinite(max_marks):
        return None
    if not 0 <= marks_obtained <= max_marks:
        return None
    return round((marks_obtained / max_marks) * 100.0, 2)


def format_percentage(percentage):
    if percentage is None or not math.isfinite(percentage) or not 0 <= percentage <= 100:
        return "—"
    return f"{percentage:.2f}%"


def calculate_grade(percentage):
    if percentage is None or not math.isfinite(percentage) or not 0 <= percentage <= 100:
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


def mark_highest_marks(records, group_key=None, value_key="marks_obtained"):
    """Flag record(s) sharing the highest non-null value within each group.

    Ties are all flagged. Missing (None) values are never flagged as highest.
    """
    max_by_group = {}
    for record in records:
        value = record.get(value_key)
        if value is None:
            continue
        group = record.get(group_key) if group_key else "__all__"
        if group not in max_by_group or value > max_by_group[group]:
            max_by_group[group] = value

    for record in records:
        value = record.get(value_key)
        group = record.get(group_key) if group_key else "__all__"
        record["is_highest_marks"] = (
            value is not None
            and group in max_by_group
            and value == max_by_group[group]
        )
    return records


GRADE_RANK = {
    grade: idx for idx, (grade, _min_score, _label) in enumerate(GRADE_BANDS)
}
GRADE_RANK["N/A"] = len(GRADE_BANDS)

SUBJECT_SORT_OPTIONS = (
    ("name_asc", "Subject Name: A–Z"),
    ("name_desc", "Subject Name: Z–A"),
    ("avg_desc", "Average %: Highest First"),
    ("avg_asc", "Average %: Lowest First"),
    ("grade_desc", "Grade: Highest to Lowest"),
)
ALLOWED_SUBJECT_SORTS = frozenset(key for key, _label in SUBJECT_SORT_OPTIONS)


def sort_subject_performance(subjects, sort_key=""):
    """Return subjects sorted by an allowlisted option with stable name tie-breaking.

    Invalid or empty sort keys fall back to the existing default order:
    average percentage descending (nulls last), then subject name A-Z.
    """
    effective_sort = sort_key if sort_key in ALLOWED_SUBJECT_SORTS else ""
    items = list(subjects)

    # Pre-sort by subject name A-Z (case-insensitive) for stable tie-breaking.
    items.sort(
        key=lambda s: (
            (s.get("subject_name") or "").lower(),
            (s.get("subject_code") or "").lower(),
        )
    )

    if effective_sort == "name_asc":
        return items
    if effective_sort == "name_desc":
        items.sort(
            key=lambda s: (s.get("subject_name") or "").lower(),
            reverse=True,
        )
        return items
    if effective_sort == "avg_asc":
        items.sort(
            key=lambda s: (
                s.get("average_percentage") is None,
                s.get("average_percentage") or 0,
            )
        )
        return items
    if effective_sort == "grade_desc":
        items.sort(
            key=lambda s: GRADE_RANK.get(s.get("grade"), len(GRADE_BANDS))
        )
        return items

    # Default and "avg_desc": highest average first, nulls last.
    items.sort(
        key=lambda s: (
            s.get("average_percentage") is None,
            -(s.get("average_percentage") or 0),
        )
    )
    return items
