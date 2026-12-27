import unittest
from unittest.mock import patch

from app import app
import content_loader as content
from curriculum_audit import unit_checks
import grade1_plan as plan


class GradeOneTests(unittest.TestCase):
    def test_plan_coverage(self):
        weeks = plan.build_plan()
        self.assertEqual(len(weeks), 36)
        self.assertTrue(all(len(prompts) == 7 for _, prompts, _ in weeks))
        urls = [url for _, _, resources in weeks for url, _ in resources]
        self.assertEqual(len(set(urls)), len(urls))
        self.assertEqual(sum(url.startswith("/lesson/") for url in urls), 42)
        self.assertEqual(sum(url.startswith("/quiz/") for url in urls), 9)
        page = app.test_client().get("/plan/grade1").get_data(as_text=True)
        self.assertEqual(page.count("Cumulative review"), 4)
        for url in urls:
            self.assertIn(f'href="{url}"', page)

    def test_schedule_rejects_missing_lessons_and_weeks(self):
        with patch.dict(plan.LESSONS, math={}), self.assertRaises(ValueError):
            plan.build_plan()
        with patch.object(plan, "PROMPTS", plan.PROMPTS[:-1]), self.assertRaises(ValueError):
            plan.build_plan()

    def test_unit_quiz_allowlist(self):
        client = app.test_client()
        self.assertEqual(client.get("/quiz/unit/grade1/math/counting_review").status_code, 404)
        for key in ("math_quiz", "../draft", "stories", ""):
            course = content.load_course("grade1", "math")
            course["units"][0]["quiz_id"] = key
            with self.subTest(key=key), self.assertRaises(ValueError):
                content.unit_quizzes(course)

    def test_unit_questions_stay_in_unit(self):
        course = content.load_course("grade1", "math")
        quiz = content.load_quiz("grade1", "math", "joining")
        quiz["questions"][0]["lesson_id"] = "word_problems"
        with patch.object(content, "load_quiz", return_value=quiz), self.assertRaises(ValueError):
            list(unit_checks(course, "grade1/math"))

    def test_navigation_across_units(self):
        client = app.test_client()
        page = client.get("/lesson/grade1/math/addition_practice").get_data(as_text=True)
        self.assertIn('/lesson/grade1/math/subtraction_basics', page)
        path = "/quiz/unit/grade1/math/joining"
        self.assertIn(path, page)
        self.assertIn(f'href="{path}"', client.get(path).get_data(as_text=True))
