"""Run with python -m unittest discover -s tests -p test_quiz_content.py -v."""
import json
from pathlib import Path
import unittest

import content_loader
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
                if path.stem == course.get("quiz_id"):
                    continue
            unreferenced.append(str(path.relative_to(root.parent)))

        if unreferenced:
            self.fail("Quizzes not referenced by their course.json quiz_id "
                      "(check for drafts or omissions):\n" + "\n".join(unreferenced))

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
