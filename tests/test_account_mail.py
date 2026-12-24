import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask

import account_mail


class MailTests(unittest.TestCase):
    def test_local_mail_only_for_loopback(self):
        app = Flask(__name__)
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"ACADEMY_MAIL_OUTBOX": folder, "ACADEMY_ACCESS": "local"}, clear=True):
            with app.test_request_context("/", environ_base={"REMOTE_ADDR": "192.0.2.1"}):
                self.assertFalse(account_mail.configured())
            with app.test_request_context("/", environ_base={"REMOTE_ADDR": "127.0.0.1"}):
                self.assertTrue(account_mail.configured())
                account_mail.deliver("parent@example.com", "verify", "sample-code")
                message = next(Path(folder).glob("verify-*.txt")).read_text()
                self.assertIn("sample-code", message)
                self.assertIn("parent@example.com", message)

    def test_smtp_requires_tls_before_credentials(self):
        settings = dict(ACADEMY_SMTP_HOST="mail.example.com", ACADEMY_SMTP_USER="example",
                        ACADEMY_SMTP_PASSWORD="test", ACADEMY_MAIL_FROM="academy@example.com")
        with patch.dict(os.environ, settings, clear=True), patch("account_mail.smtplib.SMTP") as smtp:
            with Flask(__name__).test_request_context("/"):
                account_mail.deliver("parent@example.com", "verify", "test-code")
                connection = smtp.return_value.__enter__.return_value
                self.assertEqual([call[0] for call in connection.method_calls],
                                 ["starttls", "login", "send_message"])
                self.assertIn("test-code", connection.send_message.call_args.args[0].get_content())
                connection.starttls.side_effect = OSError
                with self.assertRaises(OSError):
                    account_mail.deliver("parent@example.com", "verify", "other-code")
                self.assertEqual(connection.send_message.call_count, 1)
