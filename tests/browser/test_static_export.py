"""Exercise a newly built archive with no Flask endpoints available."""
from hashlib import sha256
from html import unescape
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from zipfile import ZipFile

from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from werkzeug.serving import make_server
from werkzeug.wrappers import Request, Response

import content_loader

ROOT = Path(__file__).resolve().parents[2]


class StaticBrowserTest(unittest.TestCase):
    def test_practice(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        subprocess.run([sys.executable, "static_site.py", "--output", folder.name],
                       cwd=ROOT, check=True)
        archive = ZipFile(next(Path(folder.name).glob("*.zip")))
        self.addCleanup(archive.close)
        # Check the entire archive, including courses outside the browser samples.
        for item in content_loader.get_available_courses():
            grade, subject = item["grade"], item["subject"]
            course = content_loader.load_course(grade, subject)
            key = f"{grade}/{subject}"
            if grade == "grade1":
                overview = unescape(archive.read(f"course/{key}.html").decode())
                self.assertIn(course["readiness"], overview, key)
            quiz = archive.read(f"quiz/{key}.html").decode()
            expected = {}
            for name, check in course["assessment"].items():
                path = f"/lesson/{key}/{name}"
                lesson = unescape(archive.read(path[1:] + ".html").decode())
                self.assertIn(check["task"], lesson, path)
                if "evidence" in check:
                    self.assertIn(check["evidence"], lesson, path)
                for number in check["questions"]:
                    expected[str(number)] = path
            actual = re.findall(r'data-question-id="(\d+)".*?class="review-lesson">\s*<a href="([^"]+)"',
                                quiz, re.S)
            self.assertEqual(len(actual), len(expected), key)
            self.assertEqual(dict(actual), expected, key)

        unexpected = []
        css = archive.read("static/css/style.css")
        self.assertNotIn(b"\r", css)
        css_query = b"v=" + sha256(css).hexdigest()[:10].encode()
        stylesheet_requests = []

        @Request.application
        def serve(request):
            name = request.path.lstrip("/") or "index.html"
            if name not in archive.namelist():
                name += ".html"
            is_css = name == "static/css/style.css"
            if is_css:
                stylesheet_requests.append(request.query_string)
            if (request.method != "GET" or request.query_string != (css_query if is_css else b"")
                    or name not in archive.namelist()):
                unexpected.append((request.method, request.full_path))
                return Response(status=404)
            mime = "text/css" if name.endswith(".css") else "text/html"
            return Response(archive.read(name), mimetype=mime,
                            headers={"Content-Security-Policy": "default-src 'self'; connect-src 'none'; "
                                     "form-action 'none'; script-src 'unsafe-inline'; "
                                     "style-src 'self' 'unsafe-inline'; img-src 'self' data:"})

        server = make_server("127.0.0.1", 0, serve)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        options = webdriver.FirefoxOptions()
        options.add_argument("-headless")
        options.binary_location = shutil.which("firefox")
        driver = webdriver.Firefox(options=options, service=Service(shutil.which("geckodriver")))
        self.addCleanup(driver.quit)
        origin = f"http://127.0.0.1:{server.server_port}"
        driver.set_window_size(420, 840)
        for path in ["/", "/privacy", "/dashboard", "/course/grade1/math",
                     "/lesson/grade1/math/counting_review"]:
            driver.get(origin + path)
            self.assertIn("Standard Bearer Academy", driver.title)
        driver.get(origin + "/grade/grade1")
        driver.find_element("css selector", 'a[href="/plan/grade1"]').click()
        self.assertEqual(len(driver.find_elements("css selector", '[id^="week-"]')), 36)
        self.assertTrue(driver.execute_script("return document.documentElement.scrollWidth <= innerWidth"))
        for grade, subject, score, check in [("grade1", "math", 1, ""), ("grade1", "math", 3, ""),
                                            ("grade10", "bible", None, ""),
                                            ("grade1", "math", 2, "joining"),
                                            ("grade1", "math", 4, "stories")]:
            course = content_loader.load_course(grade, subject)
            quiz = content_loader.load_quiz(grade, subject, check or course["quiz_id"])
            questions = quiz["questions"]
            total = len(questions)
            score = total if score is None else score
            answers = {str(q["id"]): (q["correct"] + int(i >= score)) % len(q["options"])
                       for i, q in enumerate(questions)}
            driver.get(f"{origin}/quiz/unit/{grade}/{subject}/{check}" if check
                       else f"{origin}/quiz/{grade}/{subject}")
            self.assertFalse(driver.find_element("css selector", ".review-lesson").is_displayed())
            if score == 3:
                driver.find_element("id", "shuffleChoices").click()
                self.assertEqual(driver.find_element("id", "shuffleStatus").text, "Choices shuffled.")
            driver.execute_script("""
                for (const [id, value] of Object.entries(arguments[0]))
                    document.querySelector('input[name="q'+id+'"][value="'+value+'"]').click();
                document.getElementById('submitQuiz').click();
            """, answers)
            WebDriverWait(driver, 5).until(lambda d: d.find_element("id", "scoreFraction").text)
            self.assertEqual(driver.find_element("id", "scoreFraction").text,
                             f"{score} out of {total} correct")
            self.assertEqual(driver.find_element("id", "scoreDisplay").text,
                             f"{round(score / total * 100)}%")
            self.assertFalse(driver.find_element("id", "shuffleChoices").is_enabled())
            for question in questions:
                card = driver.find_element("css selector", f'[data-question-id="{question["id"]}"]')
                link = card.find_element("css selector", ".review-lesson a")
                self.assertTrue(link.is_displayed())
                lesson = question["lesson_id"] if check else next(name for name, check in course["assessment"].items()
                              if question["id"] in check["questions"])
                self.assertEqual(link.get_attribute("href"), f"{origin}/lesson/{grade}/{subject}/{lesson}")
                self.assertEqual(link.get_attribute("target"), "_blank")
                label = card.find_element("css selector", ".option-label.correct")
                self.assertEqual(label.text, question["options"][question["correct"]])
                self.assertIn(question["explanation"], card.find_element("css selector", ".explanation").text)
            if score < total:
                driver.find_element("id", "reviewMissed").click()
                self.assertTrue(driver.find_element("id", "reviewNavigation").is_displayed())
            self.assertEqual(driver.execute_script("return localStorage.length + sessionStorage.length"), 0)
            self.assertEqual(driver.get_cookies(), [])
        self.assertIn(css_query, stylesheet_requests)
        self.assertEqual(unexpected, [])
