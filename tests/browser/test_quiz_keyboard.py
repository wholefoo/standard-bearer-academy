"""Native keyboard navigation on the Flask-rendered quiz, not a simulated DOM."""
import shutil
import threading
import unittest
from unittest.mock import patch

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from werkzeug.serving import make_server


class QuizKeyboardTest(unittest.TestCase):
    def setUp(self):
        with patch('db.init_db'):
            from app import app

        # Serve real templates and styles, but never write scores or load analytics.
        self.submissions = []

        def serve(environ, start_response):
            if environ['REQUEST_METHOD'] == 'POST':
                self.submissions.append(environ['PATH_INFO'])
                start_response('400 Bad Request', [])
                return [b'']

            def respond(status, headers, exc_info=None):
                headers.append(('Content-Security-Policy', "script-src 'self' 'unsafe-inline'"))
                return start_response(status, headers, exc_info)

            return app(environ, respond)

        server = make_server('127.0.0.1', 0, serve)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        options = webdriver.FirefoxOptions()
        options.add_argument('-headless')
        options.add_argument('--width=1000')
        options.add_argument('--height=640')
        options.binary_location = shutil.which('firefox')
        self.browser = webdriver.Firefox(options=options, service=Service(shutil.which('geckodriver')))
        self.addCleanup(self.browser.quit)
        self.browser.get(f'http://127.0.0.1:{server.server_port}/quiz/grade1/math')

    def press(self, key):
        # Element.send_keys can focus/scroll the target itself, masking broken jumps.
        webdriver.ActionChains(self.browser).send_keys(key).perform()

    def assert_focus(self, selector):
        active = self.browser.switch_to.active_element
        self.assertEqual(active, self.browser.find_element(By.CSS_SELECTOR, selector), selector)
        self.assertTrue(active.is_displayed(), selector)
        # Button outlines transition from zero width on focus.
        WebDriverWait(self.browser, 2, poll_frequency=0.05).until(lambda d: d.execute_script('''
            const e = arguments[0], r = e.getBoundingClientRect(), s = getComputedStyle(e);
            return e.matches(':focus-visible') && parseFloat(s.outlineWidth) > 0 &&
                s.outlineColor !== 'rgba(0, 0, 0, 0)' &&
                r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth &&
                e.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
        ''', active), f'{selector} lacks a visible, unobscured focus indicator')

    def test_nonadjacent_gaps(self):
        cards = self.browser.find_elements(By.CSS_SELECTOR, '.question-card')
        self.assertGreaterEqual(len(cards), 5)
        # Tab through the page header and breadcrumbs to the first group.
        for _ in range(15):
            self.press(Keys.TAB)
            if self.browser.switch_to.active_element.tag_name == 'input':
                break
        selected = []
        for number, card in enumerate(cards, 1):
            radio = card.find_element(By.CSS_SELECTOR, 'input[type=radio]')
            self.assertEqual(self.browser.switch_to.active_element, radio)
            if number not in (2, 4):
                self.press(Keys.SPACE)
                self.assertTrue(radio.is_selected())
                selected.append(radio)
            self.press(Keys.TAB)

        self.assert_focus('#submitQuiz')
        self.press(Keys.ENTER)
        # Skip both gaps, wrap, then fill them. Each jump must put the button
        # exactly one Tab after the focused group, even after selecting an answer.
        for number, answer, key in [(2, False, Keys.SPACE), (4, False, Keys.ENTER),
                                    (2, True, Keys.ENTER), (4, True, Keys.SPACE)]:
            self.assert_focus(f'input[name=q{number}][value="0"]')
            radio = self.browser.switch_to.active_element
            self.assertFalse(radio.is_selected())
            if answer:
                self.press(Keys.SPACE)
                self.assertTrue(radio.is_selected())
                selected.append(radio)
            self.press(Keys.TAB)
            self.assert_focus('#nextUnanswered')
            label = 'Jump to Submit Quiz' if len(selected) == len(cards) else 'Next unanswered question'
            self.assertEqual(self.browser.switch_to.active_element.text, label)
            self.press(key)

        self.assert_focus('#submitQuiz')
        self.assertTrue(all(radio.is_selected() for radio in selected))
        self.assertEqual(self.submissions, [])
