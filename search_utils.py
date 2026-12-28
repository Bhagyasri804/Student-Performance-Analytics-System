def escape_like(value):
    """Escape special characters in a SQLite LIKE parameter."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

def contains_pattern(value):
    return "%" + escape_like(value) + "%"
