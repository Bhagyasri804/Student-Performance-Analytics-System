from analytics.grading import sort_subject_performance

def filter_subjects(subjects, search="", sort=""):
    needle = search.strip().casefold()
    selected = [
        subject for subject in subjects
        if not needle or needle in str(subject.get("subject_name") or "").casefold()
        or needle in str(subject.get("subject_code") or "").casefold()
    ]
    return sort_subject_performance(selected, sort)
