"""Run with python -m unittest discover -s tests -p test_lesson_listings.py -v."""
from pathlib import Path
import unittest

import content_loader


class LessonListingTest(unittest.TestCase):
    def test_catalog_lists_each_course_once(self):
        root = Path(content_loader.LESSONS_DIR)
        expected = [path.parent.relative_to(root).parts
                    for path in root.glob("*/*/course.json")]
        self.assertTrue(expected, "No course.json files found under lessons/")
        actual = [(course["grade"], course["subject"])
                  for course in content_loader.get_available_courses()]
        self.assertCountEqual(actual, expected)

    def test_course_metadata_matches_directories(self):
        root = Path(content_loader.LESSONS_DIR)
        paths = sorted(root.glob("*/*/course.json"))
        self.assertTrue(paths, "No course.json files found under lessons/")
        for path in paths:
            grade, subject = path.parent.relative_to(root).parts
            course = content_loader.load_course(grade, subject)
            for field, expected in (("grade", grade), ("subject", subject)):
                with self.subTest(path=str(path.relative_to(root.parent)), field=field):
                    actual = course.get(field, "<missing>")
                    self.assertEqual(actual, expected,
                                     f"{field} is {actual!r}, directory is {expected!r}")

    def test_each_unit_has_lessons(self):
        root = Path(content_loader.LESSONS_DIR)
        paths = sorted(root.glob("*/*/course.json"))
        self.assertTrue(paths, "No course.json files found under lessons/")
        for path in paths:
            grade, subject = path.parent.relative_to(root).parts
            course = content_loader.load_course(grade, subject)
            for position, unit in enumerate(course["units"], start=1):
                with self.subTest(path=str(path.relative_to(root.parent)), unit=position):
                    lessons = unit.get("lessons", [])
                    self.assertIsInstance(lessons, list)
                    self.assertTrue(lessons, "Unit must list at least one lesson")

    def test_unlisted_lessons(self):
        root = Path(content_loader.LESSONS_DIR)
        folders = sorted({path.parent for path in root.glob("*/*/*.json")})
        self.assertTrue(folders, "No course data found under lessons/")
        unlisted = []
        for folder in folders:
            grade, subject = folder.relative_to(root).parts
            course = content_loader.load_course(grade, subject) or {}
            listed = {
                lesson_id
                for unit in course.get("units", [])
                for lesson_id in unit.get("lessons", [])
            }
            for path in sorted(folder.glob("*.json")):
                if path.name == "course.json" or path.stem == course.get("quiz_id"):
                    continue
                if path.stem in listed:
                    continue
                # A draft quiz may not yet have a quiz_id in the course.
                data = content_loader.load_lesson(grade, subject, path.stem)
                if "questions" in data and "content" not in data:
                    continue
                unlisted.append(str(path.relative_to(root.parent)))

        if unlisted:
            self.fail("Lessons not listed in any unit of their course.json "
                      "(check for drafts or omissions):\n" + "\n".join(unlisted))
