"""Opt-in Firefox test. Requires a local PostgreSQL role with CREATEDB."""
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
from werkzeug.serving import make_server


class FamilyFlowTest(unittest.TestCase):
    def test_register_sign_out_and_return(self):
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
        from app import app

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

        email = "parent@example.com"
        submit(family="Pine Grove", email=email, password=password, confirm=password)
        self.assertEqual(browser.current_url, base + "/family")
        self.assertIn("Pine Grove", browser.find_element(By.TAG_NAME, "main").text)
        submit()
        browser.get(base + "/family")
        self.assertEqual(browser.current_url, base + "/login")
        submit(email=email, password=password)
        browser.refresh()
        self.assertEqual(browser.current_url, base + "/family")
        self.assertIn("Pine Grove", browser.find_element(By.TAG_NAME, "main").text)
        self.assertIn(email, browser.find_element(By.TAG_NAME, "main").text)
