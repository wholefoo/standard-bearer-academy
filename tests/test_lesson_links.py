"""Run with python -m unittest discover -s tests -p test_lesson_links.py -v."""
from collections import Counter
from html.parser import HTMLParser
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from xml.etree import ElementTree

from flask import template_rendered

from content_loader import get_available_courses, load_course, load_lesson


class CardLinks(HTMLParser):
    def __init__(self, card_class):
        super().__init__()
        self.card_class = card_class
        self.paths = []
        self.headings = {}
        self.current_path = None
        self.heading_tag = None

    def matches_link(self, attributes):
        return self.card_class in (attributes.get("class") or "").split()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "a" and self.matches_link(attributes):
            self.current_path = attributes.get("href") or ""
            self.paths.append(self.current_path)
            self.headings[self.current_path] = ""
        elif self.current_path is not None:
            if self.card_class == "grade-card":
                if "grade-label" in (attributes.get("class") or "").split():
                    self.heading_tag = tag
            elif tag == "h3":
                self.heading_tag = tag

    def handle_data(self, data):
        if self.heading_tag:
            self.headings[self.current_path] += data

    def handle_endtag(self, tag):
        if tag in (self.heading_tag, "a"):
            self.heading_tag = None
        if tag == "a":
            self.current_path = None


class LessonLinks(CardLinks):
    def __init__(self, response):
        super().__init__(card_class=None)
        self.feed(response.get_data(as_text=True))
        self.close()

    def matches_link(self, attributes):
        return urlsplit(attributes.get("href") or "").path.startswith("/lesson/")


class LessonLinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The content routes don't need the database initialized at import.
        with patch("db.init_db"):
            from app import app
        cls.client = app.test_client()

    def get_page(self, path):
        response = self.client.get(path, follow_redirects=False)
        self.assertEqual(response.status_code, 200,
                         f"{path}: {response.status} {response.location or ''}")
        return response

    def assert_unique(self, urls, source):
        duplicates = [url for url, count in Counter(urls).items() if count > 1]
        self.assertFalse(duplicates, f"Duplicate URLs in {source}: {duplicates}")

    def assert_card_links(self, page, card_class, expected):
        cards = CardLinks(card_class)
        cards.feed(self.get_page(page).get_data(as_text=True))
        cards.close()
        counts = Counter(cards.paths)
        missing = sorted(expected - counts.keys())
        duplicates = sorted(path for path, n in counts.items() if n > 1)
        unknown = sorted(counts.keys() - expected)
        if missing or duplicates or unknown:
            self.fail(f"{page} {card_class}: missing={missing}, duplicates={duplicates}, "
                      f"unknown={unknown}")
        return cards

    def test_homepage_grade_cards(self):
        from app import GRADE_LEVELS

        self.assertTrue(GRADE_LEVELS, "No grades configured")
        names = {f"/grade/{key}": grade["name"] for key, grade in GRADE_LEVELS.items()}
        cards = self.assert_card_links("/", "grade-card", set(names))
        for path, name in names.items():
            with self.subTest(destination=path):
                label = " ".join(cards.headings[path].split())
                self.assertTrue(label, "Missing or blank homepage grade label")
                self.assertEqual(label, " ".join(name.split()))

    def test_dashboard_grade_cards(self):
        from app import GRADE_LEVELS, USER_ROLES

        self.assertTrue(USER_ROLES, "No roles configured")
        self.assertTrue(GRADE_LEVELS, "No grades configured")
        expected = {f"/grade/{grade}" for grade in GRADE_LEVELS}
        for role in USER_ROLES:
            with self.subTest(role=role):
                self.assert_card_links(f"/dashboard?role={role}", "grade-card", expected)

    def test_grade_course_cards(self):
        from app import GRADE_LEVELS

        courses = get_available_courses()
        self.assertTrue(courses, "No courses discovered")
        grades = set(GRADE_LEVELS) | {course["grade"] for course in courses}
        for grade in sorted(grades):
            page = f"/grade/{grade}"
            with self.subTest(page=page):
                titles = {
                    f"/course/{grade}/{course['subject']}": course["title"]
                    for course in courses if course["grade"] == grade
                }
                cards = self.assert_card_links(page, "subject-card", set(titles))
                for path, title in titles.items():
                    with self.subTest(course=path):
                        heading = " ".join(cards.headings[path].split())
                        self.assertTrue(heading, "Missing or blank course card heading")
                        self.assertEqual(heading, " ".join(title.split()))

    def test_catalog_lesson_links(self):
        courses = get_available_courses()
        self.assertTrue(courses, "No courses discovered")
        expected = []
        rendered = []

        def capture(sender, template, **kwargs):
            rendered.append(template.name)

        secondary_rendered = False
        for course in courses:
            grade, subject = course["grade"], course["subject"]
            course_path = f"/course/{grade}/{subject}"
            # Read the manifest directly: get_all_lessons_for_course skips
            # missing files, which also hides them from the sitemap.
            manifest = load_course(grade, subject)
            ids = [lid for unit in manifest["units"] for lid in unit["lessons"]]
            paths = [f"/lesson/{grade}/{subject}/{lid}" for lid in ids]
            expected.extend(paths)
            headings = {}
            with self.subTest(course=course_path):
                self.assertTrue(paths, "Empty lesson list")
                links = LessonLinks(self.get_page(course_path))
                headings = links.headings
                self.assert_unique(links.paths, course_path)
                self.assertEqual(links.paths, paths)

            for index, (lesson_id, path) in enumerate(zip(ids, paths)):
                with self.subTest(lesson=path):
                    lesson = load_lesson(grade, subject, lesson_id)
                    self.assertIsNotNone(lesson, f"Missing lessons/{grade}/{subject}/{lesson_id}.json")
                    self.assertEqual(lesson["id"], lesson_id)
                    with self.subTest(course=course_path):
                        heading = " ".join(headings.get(path, "").split())
                        self.assertTrue(heading, "Missing or blank lesson heading")
                        self.assertEqual(heading, " ".join(lesson["title"].split()))
                    rendered.clear()
                    with template_rendered.connected_to(capture, self.client.application):
                        page = self.get_page(path)
                    template = "lesson_civics.html" if "scripture_connection" in lesson else "lesson.html"
                    self.assertEqual(rendered, [template])
                    if template == "lesson_civics.html" and grade in {
                        f"grade{n}" for n in range(6, 13)
                    }:
                        secondary_rendered = True
                    neighbors = paths[max(0, index - 1):index] + paths[index + 1:index + 2]
                    self.assertEqual(LessonLinks(page).paths, neighbors)

        with self.subTest(source="catalog"):
            self.assert_unique(expected, "course manifests")
            self.assertTrue(secondary_rendered, "No secondary lesson rendered lesson_civics.html")

        sitemap = self.get_page("/sitemap.xml")
        root = ElementTree.fromstring(sitemap.data)
        locations = [node.text for node in root.findall("{*}url/{*}loc")]
        with self.subTest(source="sitemap"):
            self.assert_unique(locations, "sitemap")
            lessons = [url for url in locations if urlsplit(url).path.startswith("/lesson/")]
            origin = sitemap.request.url_root.rstrip("/")
            self.assertCountEqual(lessons, [origin + path for path in expected])
