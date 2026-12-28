def validated_subject_ids(connection, raw_ids):
    ids = set()
    for raw in raw_ids:
        try:
            sid = int(raw)
        except (ValueError, TypeError):
            raise ValueError("Invalid subject selection.") from None
        if not 1 <= sid <= 2**63 - 1:
            raise ValueError("Invalid subject selection.")
        ids.add(sid)
    if ids:
        # Read existing subject IDs once and verify the complete selection.
        existing = {row[0] for row in connection.execute("SELECT id FROM subjects")}
        if not ids.issubset(existing):
            raise ValueError("One or more selected subjects no longer exist.")
    return sorted(ids)
