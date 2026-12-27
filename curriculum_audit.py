"""Offline content checks and editorial review lists. Run python curriculum_audit.py."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

import content_loader as content

GRADES = ["prek", "kindergarten"] + [f"grade{i}" for i in range(1, 13)]
CORE = {"bible", "civics", "history", "math", "reading", "science"}
ELECTIVES = {"technology", "creative_writing", "life_skills"}


def subjects(grade):
    year = GRADES.index(grade) - 1
    return (CORE | ({"art_science_projects"} if year <= 8 else set())
            | (ELECTIVES if year >= 6 else set()))


def required(record, field, location, kind=str):
    value = record.get(field) if isinstance(record, dict) else None
    if not isinstance(value, kind) or not (value.strip() if kind is str else value):
        raise ValueError(f"{location}: missing or invalid {field}")
    return value


def strings(record, field, location):
    entries = required(record, field, location, list)
    if not all(isinstance(x, str) and x.strip() for x in entries):
        raise ValueError(f"{location}: blank or invalid {field} entry")
    return entries


def validate_lesson(lesson, location):
    for name in ("title", "scripture"):
        required(lesson, name, location)
    if "scripture_connection" not in lesson:
        for name in ("objective", "memory_verse", "activity"):
            required(lesson, name, location)
        for name in ("discussion", "content"):
            strings(lesson, name, location)
        return
    strings(lesson, "key_concepts", location)
    for section in required(lesson, "content", location, list):
        required(section, "heading", location)
        strings(section, "paragraphs", location)
    for reflection in required(lesson, "reflection_questions", location, list):
        for name in ("question", "guidance"):
            required(reflection, name, location)
    connection = required(lesson, "scripture_connection", location, dict)
    for verse in required(connection, "verses", location, list):
        for name in ("reference", "text", "commentary"):
            required(verse, name, location)


def normalize(text):
    return " ".join(text.casefold().split())


def validate_question(question, location):
    required(question, "question", location)
    options = strings(question, "options", location)
    choices = {normalize(o) for o in options}
    if len(choices) != len(options):
        raise ValueError(f"{location}: duplicate choices")
    key = question.get("correct")
    if len(options) < 2 or type(key) is not int or not 0 <= key < len(options):
        raise ValueError(f"{location}: invalid answer index")
    reason = normalize(required(question, "explanation", location)).rstrip(".! ")
    if (len(reason.split()) < 5 or reason in {x.rstrip(".! ") for x in choices}
            or reason in {"the correct answer is " + x.rstrip(".! ") for x in choices}
            or reason.startswith(("todo", "tbd", "placeholder", "explanation coming soon"))):
        raise ValueError(f"{location}: explanation needs a reason or example")


def check_distribution(questions, location):
    groups = defaultdict(list)
    for q in questions:
        groups[len(q["options"])].append(q["correct"])
    for size, keys in groups.items():
        if len(keys) < size:
            continue
        counts = Counter(keys)
        if (max(counts.values()) > (len(keys) + size - 1) // size + 1
                or len(counts) < size or any(a == b == c for a, b, c in zip(keys, keys[1:], keys[2:]))):
            raise ValueError(f"{location}: concentrated or repeated answer positions {keys}")


def similar_prompts(prompts):
    """Use an inverted index to skip pairs with no common words."""
    seen = defaultdict(set)
    for ref, prompt in prompts:
        words = frozenset(re.findall(r"\w+", prompt.casefold()))
        for other, tokens in sorted(set().union(*(seen[w] for w in words))):
            overlap = len(words & tokens) / len(words | tokens)
            if overlap >= 0.8:
                yield f"{other} and {ref} ({overlap:.0%})"
        for word in words:
            seen[word].add((ref, words))


STOP = set("that this with from your their will they what which about students learn identify "
           "explain understand describe lesson these have does when where into through using "
           "should according following different between".split())


def terms(text):
    return set(re.findall(r"[a-z]{4,}", text.lower())) - STOP


def alignment(lessons, questions):
    """Suggest manual checks using distinctive outcome terms, never infer mastery."""
    goals = [terms(l["objective"] if "objective" in l else " ".join(l["key_concepts"]))
             for l in lessons]
    frequency = Counter(word for goal in goals for word in goal)
    tested = [terms(q["question"] + " " + q["options"][q["correct"]]) for q in questions]
    for lesson, goal in zip(lessons, goals):
        distinct = {word for word in goal if frequency[word] == 1}
        if not any(distinct & words for words in tested):
            yield lesson["id"]


def validate_assessment(course, questions, location):
    """Require a concrete task per lesson and one primary review destination per question."""
    mapping = required(course, "assessment", location, dict)
    ids = [name for unit in course["units"] for name in unit["lessons"]]
    if len(set(ids)) != len(ids) or set(mapping) != set(ids):
        raise ValueError(f"{location}: assessment does not match lesson IDs")
    primary = course.get("grade") == "grade1"
    if primary:
        required(course, "readiness", location)
    links = []
    tasks = set()
    for name, item in mapping.items():
        path = f"{location}/{name}"
        task = normalize(required(item, "task", path))
        if len(task.split()) < 5 or task in tasks or task.startswith(("learn ", "understand ", "know ")):
            raise ValueError(f"{path}: use a distinct observable task")
        tasks.add(task)
        if primary or "evidence" in item:
            required(item, "evidence", path)
        refs = required(item, "questions", path, list)
        if any(type(qid) is not int for qid in refs):
            raise ValueError(f"{path}: invalid question ID")
        links.extend(refs)
    actual = [q["id"] for q in questions]
    if (any(type(qid) is not int for qid in actual)
            or len(set(actual)) != len(actual) or sorted(links) != sorted(actual)):
        raise ValueError(f"{location}: every question must have one review lesson")


def unit_checks(course, key):
    """Validate each optional unit assessment independently of the final quiz."""
    for qid, unit in content.unit_quizzes(course).items():
        ref = f"{key}/{qid}"
        quiz = content.load_quiz(*key.split("/"), qid)
        questions = required(quiz, "questions", ref, list)
        required(quiz, "title", ref)
        required(quiz, "description", ref)
        if quiz.get("id") != qid:
            raise ValueError(f"{ref}: quiz ID mismatch")
        for number, q in enumerate(questions, 1):
            validate_question(q, f"{ref} Q{number}")
            if type(q.get("id")) is not int or q["id"] != number or q.get("lesson_id") not in unit["lessons"]:
                raise ValueError(f"{ref}: invalid question number or lesson at Q{number}")
        if {q["lesson_id"] for q in questions} != set(unit["lessons"]):
            raise ValueError(f"{ref}: missing unit lesson coverage")
        check_distribution(questions, ref)
        yield qid, questions


def report():
    courses = {(c["grade"], c["subject"]) for c in content.get_available_courses()}
    expected = {(g, s) for g in GRADES for s in subjects(g)}
    if courses != expected:
        raise ValueError(f"Missing courses {sorted(expected - courses)}, unexpected {sorted(courses - expected)}")
    counts = Counter()
    positions = Counter()
    prompts, rows, review = [], [], []
    for grade, subject in sorted(courses, key=lambda pair: (GRADES.index(pair[0]), pair[1])):
        key = f"{grade}/{subject}"
        course = content.load_course(grade, subject)
        units = required(course, "units", key, list)
        lessons = []
        for unit in units:
            for name in required(unit, "lessons", key, list):
                lesson = content.load_lesson(grade, subject, name)
                validate_lesson(lesson, f"{key}/{name}")
                lessons.append(lesson)
        quiz = content.load_quiz(grade, subject, course["quiz_id"])
        questions = required(quiz, "questions", key, list)
        for q in questions:
            ref = f"{key} Q{q['id']}"
            validate_question(q, ref)
            prompts.append((ref, q["question"]))
            positions[chr(65 + q["correct"])] += 1
        check_distribution(questions, key)
        validate_assessment(course, questions, key)
        questions = list(questions)
        for qid, extra in unit_checks(course, key):
            counts["checks"] += 1
            questions.extend(extra)
            for q in extra:
                prompts.append((f"{key}/{qid} Q{q['id']}", q["question"]))
                positions[chr(65 + q["correct"])] += 1
        mapping = course["assessment"]
        counts["evidence"] += sum("evidence" in item for item in mapping.values())
        gaps = list(alignment(lessons, questions))
        counts["without_notes"] += sum(not mapping[name].get("evidence") for name in gaps)
        if gaps:
            review.append(f"- {key} — " + ", ".join(gaps))
        counts.update(units=len(units), lessons=len(lessons), questions=len(questions),
                      flagged=len(gaps), sources=sum(bool(l.get("primary_source")) for l in lessons))
        rows.append(f"| [{key}](lessons/{key}/course.json) | {len(units)} | {len(lessons)} | "
                    f"{len(questions)} | {len(gaps)} |")
    similar = list(similar_prompts(prompts))
    return "\n".join([
        "# Curriculum inventory", "",
        "Generated by curriculum_audit.py from the local course manifests. See [review guide](CURRICULUM_REVIEW.md).", "",
        f"All {len(courses)} planned courses across {len(GRADES)} grade levels and "
        f"{len(set(s for g, s in courses))} subjects have a course quiz. "
        f"There are {counts['checks']} additional unit quizzes. "
        f"{counts['units']} units contain {counts['lessons']} lessons. "
        f"{counts['sources']} lessons list a primary source. "
        f"All {counts['questions']} questions passed the explanation checks.", "",
        "Correct choices by position — " + ", ".join(f"{p} {positions[p]}" for p in sorted(positions)), "",
        f"All {counts['lessons']} lessons have a performance task. Each question links back to one lesson. "
        f"{counts['evidence']} lessons include additional guidance on evaluating the task. "
        "See [Sprint 2 review](ASSESSMENT_REVIEW.md) for decisions and limitations.", "",
        "## Course coverage", "",
        "| Course | Units | Lessons | Questions | Word-match flags |",
        "|---|---:|---:|---:|---:|", *rows, "",
        f"## Similar prompts ({len(similar)} pairs)", "",
        "At least 80% overlap in unique words. Check for intentional review, reused wording or distinct skills.", "",
        *(["- " + pair for pair in similar] or ["No pairs currently meet this threshold."]), "",
        f"## Word-match flags ({counts['flagged']} lessons)", "",
        f"Of these, {counts['without_notes']} lack specific teacher guidance. "
        "A performance task can assess a skill that a quiz only samples.", "",
        "Listed objectives or key concepts share no distinctive word with a prompt or its keyed answer "
        "in the same course. Inspect manually. Synonyms and number problems can trigger false alarms. "
        "A word match alone cannot establish coverage.", *review, ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Refresh CURRICULUM_INVENTORY.md")
    args = parser.parse_args()
    result = report()
    if args.write:
        Path(__file__).with_name("CURRICULUM_INVENTORY.md").write_text(result, encoding="utf-8", newline="\n")
    else:
        print(result, end="")
