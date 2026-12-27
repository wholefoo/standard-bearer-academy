from pathlib import Path
import unittest

import curriculum_audit as audit


class CurriculumIntegrityTest(unittest.TestCase):
    def test_catalog_matches_report(self):
        report = Path(audit.__file__).with_name("CURRICULUM_INVENTORY.md")
        self.assertEqual(report.read_text(encoding="utf-8"), audit.report(),
                         "Review changes and refresh with python curriculum_audit.py --write")

    def test_question_checks(self):
        q = dict(question="What is 2 + 2?", options=["3", "4"], correct=1,
                 explanation="Put two pairs together to get four.")
        audit.validate_question(q, "math Q1")
        for patch in [dict(question="  "), dict(options=["Same", " same "]),
                      dict(options=["", "4"]), dict(correct=True), dict(correct=2),
                      dict(explanation=None), dict(explanation="Correct!"),
                      dict(explanation="The correct answer is 4."),
                      dict(explanation="TODO fill this in much later")]:
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "math Q1"):
                audit.validate_question({**q, **patch}, "math Q1")

    def test_position_bias(self):
        def check(keys):
            audit.check_distribution([dict(options=list("ABCD"), correct=k) for k in keys], "quiz")
        check([3, 1, 0, 2, 2, 3, 1, 0])
        for keys in ([1, 2] * 4, [0, 1, 1, 1, 2, 2, 3, 3]):
            with self.assertRaisesRegex(ValueError, "quiz"):
                check(keys)

    def test_similar_prompts(self):
        pairs = list(audit.similar_prompts([("Q1", "Where did the Pilgrims settle?"),
                                            ("Q2", "Where did the Pilgrims first settle?"),
                                            ("Q3", "How many is a dozen?")]))
        self.assertEqual(pairs, ["Q1 and Q2 (83%)"])

    def test_outcome_flags(self):
        lessons = [dict(id="one", objective="Count pairs"),
                   dict(id="two", key_concepts=["Addition", "Subtraction"])]
        questions = [dict(question="How many pairs?", options=["One", "Two"], correct=1)]
        self.assertEqual(list(audit.alignment(lessons, questions)), ["two"])

    def test_assessment_integrity(self):
        questions = [dict(id=1), dict(id=2)]
        item = dict(task="Draw and label two plant parts.", questions=[1, 2],
                    evidence="Identify root and stem.")
        course = dict(grade="grade1", units=[dict(lessons=["plants"])],
                      readiness="Name a familiar plant.", assessment={"plants": item})
        audit.validate_assessment(course, questions, "science")
        for patch in [dict(task="Understand the main idea of plants."), dict(evidence=" "),
                      dict(questions=[]), dict(questions=[1]), dict(questions=[True, 2]),
                      dict(questions=[1, 1, 2]), dict(questions=[1, 3])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                audit.validate_assessment(dict(course, assessment={"plants": {**item, **patch}}),
                                          questions, "science")
        for patch in [dict(readiness=None), dict(assessment={"other": item})]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                audit.validate_assessment({**course, **patch}, questions, "science")

    def test_lesson_fields(self):
        with self.assertRaisesRegex(ValueError, "activity"):
            audit.validate_lesson(dict(title="Plants", scripture="Genesis 1",
                                       memory_verse="Verse", objective="Name a plant."), "unit")
        with self.assertRaisesRegex(ValueError, "paragraphs"):
            audit.validate_lesson(dict(title="Plants", scripture="Genesis 1",
                                       scripture_connection={}, key_concepts=["Roots"],
                                       content=[dict(heading="Plants", paragraphs=[" "])]), "unit")
