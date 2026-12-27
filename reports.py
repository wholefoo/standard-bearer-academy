"""Family-scoped, read-only reporting. No student selection is required."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

from content_loader import get_available_courses, get_all_lessons_for_course, load_quiz, unit_quizzes


def report_dates(args):
    dates = {}
    for key in ("start", "end"):
        raw = args.get(key, "")
        if not raw:
            continue
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
                raise ValueError
            dates[key] = date.fromisoformat(raw)
        except ValueError:
            raise ValueError("Enter a valid start and end date or leave either field blank.") from None
    if dates.get("start", date.min) > dates.get("end", date.max):
        raise ValueError("The start date must be on or before the end date.")
    return dates


# Build one event stream. Joining the raw tables to each other would multiply
# lesson counts by the number of quiz attempts. Only fetch reportable fields.
ACTIVITY = """
    WITH roster AS (
        SELECT id, display_name, grade_level, archived FROM students
        WHERE family_id = %(family)s AND role = 'student' AND id <> 1
          AND (%(student)s IS NULL OR id = %(student)s)
    ), activity AS (
        SELECT l.student_id, l.id, l.grade, l.subject, l.completed_at, l.lesson_id,
               NULL AS quiz_id, NULL AS score, NULL AS total, NULL AS percentage
        FROM completed_lessons l JOIN roster r ON r.id = l.student_id
        UNION ALL
        SELECT q.student_id, q.id, q.grade, q.subject, q.completed_at, NULL,
               q.quiz_id, q.score, q.total, q.percentage
        FROM quiz_scores q JOIN roster r ON r.id = q.student_id
    ), period AS (
        SELECT * FROM activity
        WHERE (%(start)s IS NULL OR completed_at >= %(start)s)
          AND (%(end)s IS NULL OR completed_at < %(end)s::date + 1)
    )
"""


def average(points, attempts):
    if not attempts:
        return None
    return (Decimal(points) / attempts).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def family_report(cur, family_id, dates):
    cur.execute(ACTIVITY + """
        SELECT r.id, r.display_name, r.grade_level, r.archived,
               count(p.lesson_id) AS lessons, count(p.quiz_id) AS quizzes,
               coalesce(sum(p.percentage), 0) AS points, max(p.completed_at) AS latest
        FROM roster r LEFT JOIN period p ON r.id = p.student_id
        GROUP BY r.id, r.display_name, r.grade_level, r.archived
        ORDER BY r.archived, lower(r.display_name), r.id
    """, dict(family=family_id, student=None, start=dates.get("start"), end=dates.get("end")))
    students = cur.fetchall()
    for student in students:
        student["average"] = average(student["points"], student["quizzes"])
    attempts = sum(s["quizzes"] for s in students)
    return dict(students=students, lessons=sum(s["lessons"] for s in students), quizzes=attempts,
                average=average(sum(s["points"] for s in students), attempts))


def student_report(cur, family_id, student_id, dates):
    cur.execute(ACTIVITY + """
        SELECT * FROM period ORDER BY completed_at DESC NULLS LAST, id DESC, lesson_id NULLS LAST
    """, dict(family=family_id, student=student_id, start=dates.get("start"), end=dates.get("end")))
    events = cur.fetchall()
    catalog = {(c["grade"], c["subject"]): c for c in get_available_courses()}
    courses = {}
    subject_scores = defaultdict(list)
    completed = 0
    for event in events:
        key = event["grade"], event["subject"]
        if key not in courses:
            # Never resolve a path from a retired or unrecognized database key.
            lessons, manifest = get_all_lessons_for_course(*key) if key in catalog else ([], None)
            quiz_id = manifest.get("quiz_id") if manifest else None
            quiz_titles = {}
            if quiz_id:
                for qid in [quiz_id, *unit_quizzes(manifest)]:
                    quiz = load_quiz(*key, qid)
                    if quiz:
                        quiz_titles[qid] = quiz.get("title")
            courses[key] = dict(grade=key[0], subject=key[1], done=0, total=len(lessons),
                                titles={l["id"]: l["title"] for l in lessons},
                                quiz_titles=quiz_titles)
        course = courses[key]
        if event["lesson_id"] is not None:
            completed += 1
            event["title"] = course["titles"].get(event["lesson_id"], event["lesson_id"])
            if event["lesson_id"] in course["titles"]:
                course["done"] += 1
        else:
            subject_scores[event["subject"]].append(event["percentage"])
            title = course["quiz_titles"].get(event["quiz_id"])
            event["title"] = title or event["quiz_id"]
    scores = [score for group in subject_scores.values() for score in group]
    subjects = [dict(key=key, count=len(values), average=average(sum(values), len(values)))
                for key, values in sorted(subject_scores.items())]
    return dict(events=events, courses=list(courses.values()), subjects=subjects,
                lessons=completed, quizzes=len(scores), average=average(sum(scores), len(scores)))
