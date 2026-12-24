"""Family data operations run inside the authenticated parent transaction."""


def student_records(cur, family_id, student_id):
    # Explicit columns keep account credentials, tokens and sibling data out.
    cur.execute("""
        SELECT display_name, grade_level, archived, created_at
        FROM students WHERE family_id=%s AND id=%s AND id<>1 AND role='student'
    """, (family_id, student_id))
    profile = cur.fetchone()
    if not profile:
        raise ValueError("Student outside family")
    cur.execute("""
        SELECT grade, subject, unit, lesson_id, completed_at
        FROM completed_lessons WHERE student_id=%s ORDER BY completed_at, id
    """, (student_id,))
    lessons = cur.fetchall()
    cur.execute("""
        SELECT grade, subject, unit, quiz_id, score, total, percentage, answers, results, completed_at
        FROM quiz_scores WHERE student_id=%s ORDER BY completed_at, id
    """, (student_id,))
    attempts = cur.fetchall()
    # Preserve the database's timezone-free timestamps and any legacy nulls.
    profile["created_at"] = profile["created_at"].isoformat() if profile["created_at"] else None
    for history in (lessons, attempts):
        for row in history:
            if row["completed_at"]:
                row["completed_at"] = row["completed_at"].isoformat()
    return dict(student=profile, completed_lessons=lessons, quiz_scores=attempts)


def delete_students(cur, family_id, student_id=None):
    """The caller holds the family lock, excluding selection and progress writes."""
    cur.execute("""
        SELECT id FROM students WHERE family_id=%s AND id<>1 AND role='student'
        AND (%s IS NULL OR id=%s) FOR UPDATE
    """, (family_id, student_id, student_id))
    ids = [row["id"] for row in cur.fetchall()]
    if not ids:
        return
    cur.execute("""INSERT INTO privacy_removals(recovery_id)
                   SELECT recovery_id FROM students WHERE id=ANY(%s)
                   ON CONFLICT DO NOTHING""", (ids,))
    cur.execute("""UPDATE parent_sessions SET student_id=NULL, selection_key=NULL
                   WHERE student_id=ANY(%s)""", (ids,))
    cur.execute("DELETE FROM completed_lessons WHERE student_id=ANY(%s)", (ids,))
    cur.execute("DELETE FROM quiz_scores WHERE student_id=ANY(%s)", (ids,))
    cur.execute("DELETE FROM students WHERE family_id=%s AND id=ANY(%s)", (family_id, ids))


def delete_family(cur, account):
    delete_students(cur, account["id"])
    cur.execute("DELETE FROM families WHERE id=%s AND owner_id=%s",
                (account["id"], account["parent_id"]))
    # The parent owns the password and codes. Its sessions cascade on deletion.
    cur.execute("""INSERT INTO privacy_removals(recovery_id)
                   SELECT recovery_id FROM parents WHERE id=%s ON CONFLICT DO NOTHING""",
                (account["parent_id"],))
    cur.execute("DELETE FROM parents WHERE id=%s", (account["parent_id"],))
