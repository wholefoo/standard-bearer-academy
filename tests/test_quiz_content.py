"""Run with python -m unittest discover -s tests -p test_quiz_content.py -v."""
import unittest

from content_loader import get_available_courses, load_course, load_quiz


class QuizContentTest(unittest.TestCase):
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
