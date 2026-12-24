"""Opt-in Firefox test. Requires a local PostgreSQL role with CREATEDB."""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import secrets
import shutil
import threading
import unittest
from uuid import uuid4

import psycopg2
from psycopg2.extensions import make_dsn, parse_dsn
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import Select, WebDriverWait
from contextlib import closing
from werkzeug.serving import make_server


class FamilyFlowTest(unittest.TestCase):
    def test_two_families_progress_retakes_and_reports(self):
        config = parse_dsn(os.environ["ACADEMY_TEST_ADMIN_DSN"])
        if config.get("host") != "127.0.0.1":
            self.fail("Use a local PostgreSQL test server")
        admin = psycopg2.connect(**config)
        self.addCleanup(admin.close)
        admin.autocommit = True
        database = "family_test_" + uuid4().hex
        admin.cursor().execute("CREATE DATABASE " + database)
        self.addCleanup(admin.cursor().execute, "DROP DATABASE " + database)
        os.environ["DATABASE_URL"] = make_dsn(**{**config, "dbname": database})
        os.environ["SESSION_SECRET"] = secrets.token_hex()
        os.environ["ACADEMY_ACCESS"] = "local"
        from app import app
        codes = {}
        app.config["MAIL_CAPTURE"] = lambda email, purpose, code: codes.update({(email, purpose): code})
        self.addCleanup(app.config.pop, "MAIL_CAPTURE")

        def local_only(environ, start_response):
            def respond(status, headers, exc_info=None):
                headers.append(("Content-Security-Policy", "default-src 'self' 'unsafe-inline' data:"))
                return start_response(status, headers, exc_info)
            return app(environ, respond)

        server = make_server("127.0.0.1", 0, local_only)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        options = webdriver.FirefoxOptions()
        downloads = Path(self.enterContext(TemporaryDirectory()))
        options.set_preference("browser.download.folderList", 2)
        options.set_preference("browser.download.dir", str(downloads))
        options.set_preference("browser.helperApps.neverAsk.saveToDisk", "application/json")
        options.add_argument("-headless")
        options.add_argument("--width=420")
        options.add_argument("--height=830")
        options.binary_location = shutil.which("firefox")
        browser = webdriver.Firefox(options=options, service=Service(shutil.which("geckodriver")))
        self.addCleanup(browser.quit)
        browser.get(base + "/family")
        self.assertEqual(browser.current_url, base + "/login")
        browser.find_element(By.LINK_TEXT, "Create a family account").click()
        password = secrets.token_urlsafe(20)

        def submit(**fields):
            for name, value in fields.items():
                browser.find_element(By.ID, name).send_keys(value)
            browser.find_element(By.CSS_SELECTOR, "button[type=submit]").click()

            if "family" in fields:
                self.assertEqual(browser.current_url, base + "/verify-email")
                submit(email=fields["email"], password=fields["password"],
                       code=codes[fields["email"], "verify"])
                browser.find_element(By.LINK_TEXT, "Student privacy").click()
                browser.find_element(By.CSS_SELECTOR, '[value="send"]').click()
                browser.find_element(By.ID, "code").send_keys(codes[fields["email"], "consent"])
                browser.find_element(By.ID, "password").send_keys(fields["password"])
                browser.find_element(By.CSS_SELECTOR, '[value="grant"]').click()

        email = "parent@example.com"
        submit(family="Pine Grove", email=email, password=password, confirm=password)
        self.assertEqual(browser.current_url, base + "/family")
        self.assertIn("Pine Grove", browser.find_element(By.TAG_NAME, "main").text)
        browser.find_element(By.CSS_SELECTOR, ".account-signout").click()
        browser.get(base + "/family")
        self.assertEqual(browser.current_url, base + "/login")
        browser.find_element(By.LINK_TEXT, "Forgot your password?").click()
        submit(email=email)
        password = secrets.token_urlsafe(20)
        submit(email=email, code=codes[email, "reset"], password=password, confirm=password)
        submit(email=email, password=password)
        browser.refresh()
        self.assertEqual(browser.current_url, base + "/family")
        self.assertIn("Pine Grove", browser.find_element(By.TAG_NAME, "main").text)
        self.assertIn(email, browser.find_element(By.TAG_NAME, "main").text)

        from content_loader import load_course, load_quiz
        from db import get_db

        def click(label):
            browser.find_element(By.CSS_SELECTOR, f'[aria-label="{label}"]').click()

        def add(name):
            browser.find_element(By.LINK_TEXT, "Add student").click()
            browser.find_element(By.ID, "nickname").send_keys(name)
            Select(browser.find_element(By.ID, "grade_level")).select_by_value("grade1")
            browser.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
            self.assertEqual(browser.current_url, base + "/family")

        def open_quiz(name):
            browser.get(base + "/quiz/grade1/math")
            self.assertIn(name, browser.find_element(By.CLASS_NAME, "learner-notice").text)

        def finish(misses):
            questions = load_quiz("grade1", "math", load_course("grade1", "math")["quiz_id"])["questions"]
            for i, question in enumerate(questions):
                choice = (question["correct"] + int(i < misses)) % len(question["options"])
                selector = f'input[name="q{question["id"]}"][value="{choice}"]'
                browser.find_element(By.CSS_SELECTOR, selector).find_element(By.XPATH, "..").click()
            browser.find_element(By.ID, "submitQuiz").click()
            expected = f"{len(questions) - misses} out of {len(questions)} correct"
            WebDriverWait(browser, 10).until(lambda b: b.find_element(By.ID, "scoreFraction").text == expected)

        add("Robin")
        add("Aspen")
        click("Start student mode for Robin")
        self.assertIn("Ready for your first lesson?", browser.find_element(By.TAG_NAME, "main").text)
        elementary = "/lesson/grade1/math/counting_review"
        secondary = "/lesson/grade9/civics/1_1"

        def mark(path):
            browser.get(base + path)
            if path == secondary:
                browser.find_element(By.CSS_SELECTOR, ".rq-textarea").send_keys("My reflection")
            browser.find_element(By.CSS_SELECTOR, "#lesson-progress button").click()
            WebDriverWait(browser, 10).until(
                lambda b: "Lesson completed" in b.find_element(By.ID, "lesson-progress").text)
            if path == secondary:
                self.assertEqual(browser.find_element(By.CSS_SELECTOR, ".rq-textarea").get_attribute("value"),
                                 "My reflection")
            browser.refresh()
            self.assertIn("Lesson completed", browser.find_element(By.ID, "lesson-progress").text)
            self.assertFalse(browser.find_elements(By.CSS_SELECTOR, "#lesson-progress button"))

        mark(secondary)
        mark(elementary)
        browser.get(base + "/course/grade1/math")
        self.assertIn("1 of 6 lessons completed · 17%", browser.find_element(By.CLASS_NAME, "learner-notice").text)
        self.assertIn("Completed", browser.find_element(By.CLASS_NAME, "lesson-list").text)
        browser.get(base + "/dashboard")
        browser.find_element(By.CLASS_NAME, "resume-link").click()
        self.assertEqual(browser.current_url, base + "/lesson/grade1/math/addition_basics")
        lesson_tab = browser.current_window_handle
        browser.switch_to.new_window("tab")
        open_quiz("Robin")
        finish(1)
        self.assertFalse(browser.find_element(By.ID, "saveWarning").is_displayed())
        browser.find_element(By.LINK_TEXT, "Try Again").click()
        finish(0)
        self.assertFalse(browser.find_element(By.ID, "saveWarning").is_displayed())
        open_quiz("Robin")
        original = browser.current_window_handle
        browser.switch_to.new_window("tab")
        browser.get(base + "/family")
        self.assertEqual(browser.current_url, base + "/parent/unlock")
        browser.get(base + "/family/reports")
        self.assertEqual(browser.current_url, base + "/parent/unlock")
        submit(password=password)
        click("Select Aspen")
        browser.close()
        browser.switch_to.window(original)
        finish(2)
        self.assertIn("sign-in changed", browser.find_element(By.ID, "saveStatus").text)
        self.assertFalse(browser.find_element(By.ID, "retrySave").is_displayed())
        browser.close()
        browser.switch_to.window(lesson_tab)
        browser.find_element(By.CSS_SELECTOR, "#lesson-progress button").click()
        WebDriverWait(browser, 10).until(
            lambda b: "sign-in changed" in b.find_element(By.ID, "lesson-progress").text)
        browser.get(base + "/dashboard")
        self.assertIn("Ready for your first lesson?", browser.find_element(By.TAG_NAME, "main").text)
        open_quiz("Aspen")
        finish(0)
        browser.get(base + "/family")
        browser.find_element(By.CSS_SELECTOR, ".account-signout").click()
        browser.get(base + "/login")
        submit(email=email, password=password)
        for name, score in [("Robin", 7), ("Aspen", 8)]:
            click("Select " + name)
            browser.find_element(By.LINK_TEXT, "Student dashboard").click()
            dashboard = browser.find_element(By.TAG_NAME, "main").text
            heading = browser.find_element(By.CSS_SELECTOR, ".page-header h2").text
            self.assertEqual(heading, name + "’s dashboard")
            self.assertIn(f"{score} of 8 correct", dashboard)
            self.assertIn("2 lessons completed" if name == "Robin" else "0 lessons completed", dashboard)
            if name == "Robin":
                self.assertIn("1 of 6 lessons completed", dashboard)
                self.assertIn("1 of 4 lessons completed", dashboard)
            browser.get(base + "/family")
            click("Scores for " + name)
            cards = browser.find_elements(By.CLASS_NAME, "student-card")
            self.assertEqual(len(cards), 2 if name == "Robin" else 1)
            self.assertIn(f"{score} of 8 correct", cards[-1].text)
            browser.get(base + "/family")

        def report_text():
            return browser.find_element(By.CSS_SELECTOR, "main.reports").text

        def check_layout():
            self.assertTrue(browser.execute_script(
                "return document.documentElement.scrollWidth <= window.innerWidth"))
            self.assertTrue(browser.find_element(By.ID, "print-report").is_displayed())
            # Render in memory using the browser's print styles, without saving student data.
            self.assertTrue(base64.b64decode(browser.print_page()).startswith(b"%PDF-"))

        def sign_out():
            browser.get(base + "/family")
            browser.find_element(By.CSS_SELECTOR, ".account-signout").click()

        def denied(url, hidden_name):
            browser.get(url)
            text = browser.find_element(By.TAG_NAME, "body").text
            self.assertIn("Not Found", text)
            self.assertNotIn(hidden_name, text)
            self.assertFalse(browser.find_elements(By.CSS_SELECTOR, ".activity-history"))

        # A family overview must count quiz attempts separately from lessons.
        browser.find_element(By.LINK_TEXT, "Family reports").click()
        check_layout()
        self.assertIn("Pine Grove", report_text())
        self.assertEqual([el.text for el in browser.find_elements(By.CSS_SELECTOR, ".report-totals dd")],
                         ["2", "3", "96.0%"])
        click("Report for Robin")
        first_report = browser.current_url
        check_layout()
        for item in ("Robin", "94.0%", "1 of 6 lessons", "1 of 4 lessons",
                     "Quiz · 7 of 8 · 88%", "Quiz · 8 of 8 · 100%"):
            self.assertIn(item, report_text())
        self.assertNotIn("Aspen", report_text())
        self.assertEqual(len(browser.find_elements(By.CSS_SELECTOR, ".activity-history li")), 4)
        browser.get(first_report + "?end=2000-01-01")
        self.assertIn("No saved lessons", report_text())
        browser.find_element(By.LINK_TEXT, "All dates").click()
        self.assertIn("94.0%", report_text())
        sign_out()
        browser.get(first_report)
        self.assertEqual(browser.current_url, base + "/login")

        # A second household uses a desktop viewport and a separate login.
        browser.set_window_size(1280, 900)
        browser.find_element(By.LINK_TEXT, "Create a family account").click()
        second_email = "second@example.com"
        second_password = secrets.token_urlsafe(20)
        submit(family="Cedar Hill", email=second_email, password=second_password,
               confirm=second_password)
        add("Sage")
        add("River")
        click("Select Sage")
        mark(elementary)
        open_quiz("Sage")
        finish(3)
        browser.find_element(By.LINK_TEXT, "Try Again").click()
        finish(2)
        sign_out()
        browser.get(base + "/login")
        submit(email=second_email, password=second_password)
        browser.find_element(By.LINK_TEXT, "Family reports").click()
        check_layout()
        self.assertIn("Cedar Hill", report_text())
        self.assertIn("River", report_text())
        self.assertNotIn("Robin", report_text())
        self.assertNotIn("Aspen", report_text())
        self.assertEqual([el.text for el in browser.find_elements(By.CSS_SELECTOR, ".report-totals dd")],
                         ["1", "2", "68.5%"])
        click("Report for Sage")
        second_report = browser.current_url
        check_layout()
        self.assertIn("Quiz · 5 of 8 · 62%", report_text())
        self.assertIn("Quiz · 6 of 8 · 75%", report_text())
        self.assertEqual(len(browser.find_elements(By.CSS_SELECTOR, ".activity-history li")), 3)
        denied(first_report, "Robin")
        sign_out()
        browser.get(base + "/login")
        submit(email=email, password=password)
        denied(second_report, "Sage")
        browser.get(first_report)
        self.assertIn("94.0%", report_text())

        with closing(get_db()) as conn, conn.cursor() as cur:
            cur.execute("""SELECT display_name, score FROM students
                           JOIN quiz_scores ON students.id=quiz_scores.student_id""")
            self.assertCountEqual([(r["display_name"], r["score"]) for r in cur.fetchall()],
                                  [("Robin", 7), ("Robin", 8), ("Aspen", 8), ("Sage", 5), ("Sage", 6)])
            cur.execute("""SELECT display_name, lesson_id FROM students
                           JOIN completed_lessons ON students.id=completed_lessons.student_id""")
            self.assertCountEqual([(r["display_name"], r["lesson_id"]) for r in cur.fetchall()],
                                  [("Robin", "counting_review"), ("Robin", "1_1"), ("Sage", "counting_review")])

        browser.get(base + "/family")
        browser.find_element(By.LINK_TEXT, "Change password").click()
        replacement = secrets.token_urlsafe(20)
        submit(current=password, password=replacement, confirm=replacement)
        submit(email=email, password=replacement)
        click("Export data for Robin")
        submit(password=replacement)
        download = downloads / "student-records.json"
        WebDriverWait(browser, 10).until(lambda _: download.exists() and download.stat().st_size > 0
                                        and not list(downloads.glob("*.part")))
        records = json.loads(download.read_text(encoding="utf-8"))
        self.assertEqual(records["student"]["display_name"], "Robin")
        self.assertEqual(len(records["completed_lessons"]), 2)
        self.assertEqual([quiz["score"] for quiz in records["quiz_scores"]], [7, 8])
        browser.get(base + "/family")
        click("Delete student Robin")
        submit(password=replacement, confirmation="DELETE")
        self.assertNotIn("Robin", browser.find_element(By.TAG_NAME, "main").text)
        self.assertIn("Aspen", browser.find_element(By.TAG_NAME, "main").text)
        browser.find_element(By.LINK_TEXT, "Delete family account").click()
        submit(password=replacement, confirmation="DELETE")
        self.assertIn("family account was deleted", browser.find_element(By.TAG_NAME, "main").text)
        submit(email=second_email, password=second_password)
        browser.get(second_report)
        self.assertIn("Sage", report_text())
        self.assertIn("6 of 8", report_text())

        browser.get(base + "/family/privacy")
        browser.find_element(By.CSS_SELECTOR, '[value="stop"]').click()
        self.assertIn("Saving is off", browser.find_element(By.TAG_NAME, "main").text)
        self.assertFalse(browser.find_elements(By.LINK_TEXT, "Add student"))
        browser.get(second_report)
        self.assertIn("6 of 8", report_text())
        sign_out()
        open_quiz("Guest practice")
        finish(0)
        self.assertIn("Practice quiz", browser.find_element(By.ID, "saveStatus").text)
        with closing(get_db()) as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM quiz_scores WHERE student_id=1")
            self.assertIsNone(cur.fetchone())
