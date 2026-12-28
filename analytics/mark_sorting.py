MARK_SORT_OPTIONS = (
    ("score_desc", "Percentage: highest first"),
    ("score_asc", "Percentage: lowest first"),
    ("exam_asc", "Exam name: A–Z"),
    ("recent", "Recently recorded"),
)
MARK_SORT_KEYS = {value for value, _ in MARK_SORT_OPTIONS}

def sort_marks(records, selected):
    if selected == "exam_asc":
        return sorted(records, key=lambda row: (row["exam_name"].casefold(), row["id"]))
    if selected == "recent":
        return sorted(records, key=lambda row: (row.get("created_at") or "", row["id"]), reverse=True)
    if selected in ("score_desc", "score_asc"):
        def score_key(row):
            percentage = row["percentage"]
            return (percentage is None, 0 if percentage is None else (-percentage if selected == "score_desc" else percentage), row["id"])
        return sorted(records, key=score_key)
    return list(records)

def parse_subject_id(value):
    if not value:
        return None
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise ValueError("Invalid subject filter.") from None
    if not 1 <= result <= 2**63 - 1:
        raise ValueError("Invalid subject filter.")
    return result
