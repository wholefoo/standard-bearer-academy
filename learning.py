"""Read progress only for the student selected in the current parent session."""
from dataclasses import dataclass, field

from flask import current_app, session
import psycopg2

from accounts import token_hash, transaction
from content_loader import get_all_lessons_for_course
from db import selected_student


@dataclass
class Progress:
    student: dict | None = None
    unavailable: bool = False
    completed: dict = field(default_factory=dict)
    attempts: list = field(default_factory=list)
    quiz_courses: dict = field(default_factory=dict)


def read_progress(course=None):
    token = session.get("parent_token")
    if not token:
        return Progress()
    try:
        with transaction() as cur:
            student = selected_student(cur, token_hash(token))
            if not student:
                return Progress()
            progress = Progress(student=student)
            query = """SELECT grade, subject, lesson_id FROM completed_lessons
                       WHERE student_id = %s"""
            params = [student["id"]]
            if course:
                query += " AND grade = %s AND subject = %s"
                params.extend(course)
            cur.execute(query + " ORDER BY completed_at DESC NULLS LAST, id DESC", params)
            for row in cur.fetchall():
                key = (row["grade"], row["subject"])
                progress.completed.setdefault(key, set()).add(row["lesson_id"])
            if not course:
                cur.execute("""
                    SELECT grade, subject, score, total, percentage, completed_at
                    FROM quiz_scores WHERE student_id = %s
                    ORDER BY completed_at DESC NULLS LAST, id DESC LIMIT 5
                """, (student["id"],))
                progress.attempts = cur.fetchall()
                cur.execute("""
                    SELECT grade, subject, count(*) AS attempts FROM quiz_scores
                    WHERE student_id = %s GROUP BY grade, subject
                """, (student["id"],))
                progress.quiz_courses = {(r["grade"], r["subject"]): r["attempts"]
                                         for r in cur.fetchall()}
            return progress
    except (ConnectionError, psycopg2.Error):
        current_app.logger.warning("Student progress unavailable")
        return Progress(unavailable=True)


def course_progress(lessons, completed):
    done = [lesson for lesson in lessons if lesson["id"] in completed]
    remaining = next((lesson for lesson in lessons if lesson["id"] not in completed), None)
    return dict(done=done, done_count=len(done), total=len(lessons), remaining=remaining,
                percent=round(100 * len(done) / len(lessons)) if lessons else 0)


def dashboard_courses(progress, catalog):
    # Start with recently studied courses, then quiz-only courses and the
    # student's grade. Profile edits should never hide work at another grade.
    courses = {(c["grade"], c["subject"]): c for c in catalog}
    keys = dict.fromkeys(progress.completed)
    for key in courses:
        if key in progress.quiz_courses or key[0] == progress.student["grade_level"]:
            keys.setdefault(key)
    cards = []
    for key in keys:
        if key not in courses:
            continue
        lessons, manifest = get_all_lessons_for_course(*key)
        if not lessons:
            continue
        card = course_progress(lessons, progress.completed.get(key, set()))
        cards.append({**courses[key], **card, "has_quiz": bool(manifest.get("quiz_id")),
                      "attempts": progress.quiz_courses.get(key, 0)})
    return cards
