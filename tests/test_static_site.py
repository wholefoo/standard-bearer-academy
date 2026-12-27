from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import static_site as site


class StaticValidationTests(unittest.TestCase):
    def test_dependencies(self):
        head = f'<link rel="canonical" href="{site.ORIGIN}/">'
        head += f'<link rel="stylesheet" href="{site.load_stylesheet()[1]}">'
        targets = {"/", "/" + site.STYLESHEET}
        self.assertEqual(site.validate_page("/", head + '<a href="/">Home</a>', targets), {"/"})
        for extra in ('<a href="/missing">', '<a href="/login">', '<form method="post">',
                      '<script>fetch("/")</script>', '<script>localStorage.clear()</script>',
                      '<img src="https://example.com/image">', '<script src="/"></script>',
                      '<script>gtag("event")</script>', '<iframe src="/">', head):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                site.validate_page("/", head + extra, targets)

    def assert_resource_rejected(self, fragment, kind):
        head = f'<link rel="canonical" href="{site.ORIGIN}/">'
        head += f'<link rel="stylesheet" href="{site.load_stylesheet()[1]}">'
        with self.assertRaisesRegex(ValueError, f"unexpected {kind} resource"):
            site.validate_page("/", head + fragment, {"/", "/" + site.STYLESHEET})

    def test_style_import(self):
        self.assert_resource_rejected('<style>@import "https://example.org/a.css";</style>', "CSS")

    def test_style_url(self):
        self.assert_resource_rejected("<style>p { background: URL(//example.org/a) }</style>", "CSS")

    def test_style_attribute_url(self):
        self.assert_resource_rejected('<p style="background:url(https://example.org/a)">A</p>', "CSS")

    def test_script_import(self):
        self.assert_resource_rejected('<script>import ("https://example.org/a.js")</script>', "script")

    def test_script_image(self):
        self.assert_resource_rejected('<script>new Image().src = "https://example.org/a"</script>', "script")

    def test_stylesheet_version(self):
        css = b"body {\n    color: blue;\n}\n"
        version = sha256(css).hexdigest()[:10]
        path = "/static/css/style.css"
        url = f"{path}?v={version}"
        with TemporaryDirectory() as tmp, patch.object(site, "ROOT", Path(tmp)):
            source = Path(tmp) / site.STYLESHEET
            source.parent.mkdir(parents=True)
            for newline in (b"\r\n", b"\n"):
                source.write_bytes(css.replace(b"\n", newline))
                self.assertEqual(site.load_stylesheet(), (css, url))
            head = f'<link rel="canonical" href="{site.ORIGIN}/">'
            link = f'<link rel="stylesheet" href="{url}">'
            targets = {"/", path}
            site.validate_page("/", head + link, targets)
            for bad in ("", link.replace(url, path), link.replace(version, "0000000000"),
                        link.replace(url, url + "&extra=1"), link + link,
                        link + f'<a href="/?v={version}">Home</a>'):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    site.validate_page("/", head + bad, targets)
            source.write_bytes(css + b"p {}\n")
            with self.assertRaisesRegex(ValueError, "stylesheet"):
                site.validate_page("/", head + link, targets)

    def test_archive(self):
        files = {"index.html": b"home", "about.html": b"about"}
        with TemporaryDirectory() as tmp:
            path = site.package(files, Path(tmp), "2026-12-26")
            original = path.read_bytes()
            self.assertEqual(site.package(files, Path(tmp), "2026-12-26").read_bytes(), original)
            with self.assertRaisesRegex(ValueError, "entry mismatch"):
                site.verify(path, dict(files, **{"index.html": b"oops"}))
            path.with_suffix(".sha256").write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "manifest"):
                site.verify(path, files)
            with ZipFile(path, "a") as archive:
                archive.writestr("database.sql", b"unexpected")
            with self.assertRaisesRegex(ValueError, "unexpected|Unexpected"):
                site.verify(path, files)


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("db.init_db"):
            import app
        cls.module = app

    def test_preview_counts(self):
        app = self.module
        client = app.app.test_client()
        for count in (len(app.GRADE_LEVELS), 3):
            grades = dict(list(app.GRADE_LEVELS.items())[:count])
            with patch.object(app, "GRADE_LEVELS", grades):
                html = client.get("/").get_data(as_text=True)
                self.assertEqual(html.count(f"curriculum spans {count} grade levels"), 2)
        courses = [c for c in app.get_available_courses() if c["grade"] == "grade1"][:2]
        subjects = {c["subject"]: app.SUBJECTS[c["subject"]] for c in courses}
        with patch.object(app, "get_available_courses", return_value=courses), \
                patch.object(app, "SUBJECTS", subjects), patch.object(app, "GRADE_LEVELS", grades):
            home = client.get("/").get_data(as_text=True)
            self.assertEqual("".join(line for line in home.splitlines() if "<meta " in line).count("2 courses across 2 subjects"), 3)
            self.assertIn("<strong>2 courses</strong>", home)
            for role in app.USER_ROLES:
                dashboard = client.get("/dashboard?role=" + role).get_data(as_text=True)
                self.assertEqual(dashboard.count("2 homeschool courses"), 2)
                self.assertIn("2 Christian homeschool courses", dashboard)
                self.assertEqual(dashboard.count("2 subjects and 3 grade levels"), 2)

    def test_practice_key(self):
        app = self.module.app
        routes, quizzes = site.catalog(app.config["ACADEMY_GRADES"])
        path = "/quiz/grade1/math"
        with patch("db.get_db", side_effect=AssertionError) as database:
            page = site.render(app, path, "2026-12-26").decode()
            database.assert_not_called()
        targets = routes | {"/" + f for f in site.ASSETS + site.METADATA}
        site.validate_page(path, page, targets, quizzes[path])
        with self.assertRaisesRegex(ValueError, "quiz key"):
            site.validate_page(path, page.replace("data-question-id=", "data-other=", 1),
                               targets, quizzes[path])


if __name__ == "__main__":
    unittest.main()
