"""Run with python -m unittest discover -s tests -p test_quiz_content.py -v."""
import json
import re
from pathlib import Path
import unittest
from unittest.mock import patch

import content_loader
from curriculum_audit import validate_question
from content_loader import get_available_courses, load_course, load_quiz


class QuizContentTest(unittest.TestCase):
    def test_unreferenced_quizzes(self):
        root = Path(content_loader.LESSONS_DIR)
        unreferenced = []
        for path in sorted(root.rglob("*.json")):
            if path.name == "course.json":
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            # Match the draft quiz distinction used by the lesson listing test.
            if "questions" not in data or "content" in data:
                continue
            parts = path.relative_to(root).parts
            if len(parts) == 3:
                grade, subject, _ = parts
                course = load_course(grade, subject) or {}
                if path.stem == course.get("quiz_id") or path.stem in content_loader.unit_quizzes(course):
                    continue
            unreferenced.append(str(path.relative_to(root.parent)))

        if unreferenced:
            self.fail("Quizzes not referenced by their course.json quiz_id "
                      "(check for drafts or omissions):\n" + "\n".join(unreferenced))

    def test_quiz_titles_and_introductions(self):
        for course in get_available_courses():
            grade, subject = course["grade"], course["subject"]
            quiz_id = load_course(grade, subject)["quiz_id"]
            quiz = load_quiz(grade, subject, quiz_id)
            path = f"{grade}/{subject}/{quiz_id}.json"
            for field in ("title", "description"):
                with self.subTest(path=path, field=field):
                    value = quiz.get(field)
                    self.assertTrue(isinstance(value, str) and value.strip(),
                                    f"{path}: missing or blank {field}")

    def test_rendered_quiz_titles(self):
        with patch("db.init_db"):
            from app import app

        client = app.test_client()
        quiz = load_quiz("grade1", "math", load_course("grade1", "math")["quiz_id"])
        for title in ("Counting", "Counting Quiz", "  Counting Quiz  "):
            with self.subTest(title=title), patch("app.load_quiz", return_value={**quiz, "title": title}):
                response = client.get("/quiz/grade1/math")
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertNotIn("quiz quiz", html.lower())
                self.assertIn("<title>Counting Quiz - ", html)
                self.assertIn('name="description" content="Take the Counting Quiz for ', html)
                self.assertIn('property="og:title" content="Counting Quiz - ', html)
                self.assertIn('name="twitter:title" content="Counting Quiz - ', html)
                self.assertEqual(html.count("Counting Quiz</h2>"), 2)
                schemas = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
                quizzes = [obj["name"] for obj in map(json.loads, schemas)
                           if obj.get("@type") == "Quiz"]
                self.assertEqual(quizzes, ["Counting Quiz"])

    def test_course_quiz_questions(self):
        courses = get_available_courses()
        self.assertTrue(courses, "No courses discovered")
        for course in courses:
            grade, subject = course["grade"], course["subject"]
            with self.subTest(course=f"{grade}/{subject}"):
                quiz_id = load_course(grade, subject).get("quiz_id")
                self.assertTrue(quiz_id, "Missing quiz_id")
                quiz = load_quiz(grade, subject, quiz_id)
                self.assertIsInstance(quiz, dict, f"Missing or invalid quiz: {quiz_id}")
                self.assertEqual(
                    quiz.get("id"), quiz_id,
                    f"{grade}/{subject}/{quiz_id}.json: internal id {quiz.get('id')!r} "
                    f"must match course quiz_id {quiz_id!r} and the filename stem",
                )
                questions = quiz.get("questions")
                self.assertIsInstance(questions, list)
                self.assertTrue(questions, "Empty quiz")

                # quiz.html collects answers by ID from 1 through the question count.
                for position, question in enumerate(questions, start=1):
                    with self.subTest(quiz=quiz_id, question=position):
                        self.assertIsInstance(question, dict)
                        question_id = question.get("id")
                        self.assertIs(type(question_id), int, f"Invalid ID: {question_id!r}")
                        self.assertEqual(question_id, position)

                        validate_question(question, f"{grade}/{subject}/{quiz_id}.json Q{position}")
                        options = question.get("options")
                        self.assertIsInstance(options, list)
                        self.assertTrue(options, "No answer options")
                        for index, option in enumerate(options):
                            self.assertTrue(isinstance(option, str) and option.strip(),
                                            f"Blank or invalid option at index {index}")

                        correct = question.get("correct")
                        # JSON booleans compare equal to 0 and 1 in Python.
                        self.assertIs(type(correct), int, f"Invalid correct index: {correct!r}")
                        self.assertIn(correct, range(len(options)), "Correct index out of range")
