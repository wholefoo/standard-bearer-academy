"""Privacy gates, consent lifecycle and retention use an isolated PostgreSQL cluster."""
from datetime import date
import os
from unittest.mock import patch

import db
import privacy
from test_accounts import FamilyTestCase


class PrivacyTest(FamilyTestCase):
    def post(self, decision, **fields):
        path = "/family/privacy"
        return self.client.post(path, data=dict(csrf_token=self.token(path), decision=decision, **fields))

    def verify_only(self):
        result = self.client.post("/register", data=dict(self.details, csrf_token=self.token("/register")))
        self.assertEqual(result.location, "/verify-email")
        result = self.client.post("/verify-email", data=dict(email=self.email, password=self.password,
                                  code=self.codes[self.email, "verify"], csrf_token=self.token("/verify-email")))
        self.assertEqual(result.location, "/family")

    def test_registration_closed_by_default_and_local_never_public(self):
        for env in ({"ACADEMY_ACCESS": ""}, {"ACADEMY_ACCESS": "public"},
                    {"REPLIT_DEPLOYMENT": "1"}, {"ACADEMY_ACCESS": "typo"}):
            with patch.dict(os.environ, env):
                self.assertEqual(self.client.get("/register").status_code, 403)
                self.assertEqual(self.client.post("/register", data=self.details).status_code, 403)
                self.assertNotIn('href="/register"', self.client.get("/login").text)
                self.assertEqual(self.client.get("/dashboard").status_code, 200)
        for args in (dict(headers={"X-Forwarded-For": "198.51.100.5"}),
                     dict(environ_base={"REMOTE_ADDR": "198.51.100.5"}), dict(base_url="https://example.org")):
            self.assertEqual(self.client.get("/register", **args).status_code, 403)
        self.assertFalse(self.query("SELECT 1 FROM parents WHERE email=%s", (self.email,)))

    def test_production_configuration_and_headers(self):
        config = dict(ACADEMY_ACCESS="public", ACADEMY_APPROVED_NOTICE=privacy.VERSION,
                      ACADEMY_REVIEW_DATE=date.today().isoformat(), ACADEMY_CONSENT_METHOD="internal-email-plus",
                      SECRET_KEY=self.app.secret_key, DATABASE_URL="postgresql://db.example.org/app?sslmode=verify-full")
        for key in ("OPERATOR", "CONTACT", "ADDRESS", "PHONE", "SECURITY_OWNER", "RELEASE_RECORD",
                    "PROVIDERS", "SMTP_HOST", "MAIL_FROM"):
            config["ACADEMY_"+key] = "test"
        with patch.dict(os.environ, config, clear=True), patch.dict(self.app.config, MAIL_CAPTURE=None):
            with self.app.test_request_context("/", base_url="https://example.org"):
                self.assertEqual(privacy.public_issues(), [])
                self.assertIsNone(privacy.mode())  # Test cluster lacks production TLS.
            with self.app.test_request_context("/", base_url="https://example.org"), patch(
                    "privacy.database_issues", return_value=[]):
                self.assertEqual(privacy.mode(), "public")
                for key in ("ACADEMY_APPROVED_NOTICE", "DATABASE_URL", "SECRET_KEY", "ACADEMY_REVIEW_DATE"):
                    with patch.dict(os.environ, {key: ""}):
                        self.assertIsNone(privacy.mode())
                with patch.dict(os.environ, ACADEMY_MAIL_OUTBOX="unsafe"):
                    self.assertIsNone(privacy.mode())
        result = self.app.test_cli_runner().invoke(args=["privacy-check"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("Release blocked", result.output)
        self.assertNotIn(self.app.secret_key, result.output)
        response = self.client.get("/dashboard", base_url="https://example.org")
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertIn("Strict-Transport-Security", response.headers)

    def test_verification_alone_decline_and_permission_delivery_failure(self):
        self.verify_only()
        self.assertNotIn("Add student", self.client.get("/family").text)
        self.assertEqual(self.client.post("/family/privacy", data={"decision": "stop"}).status_code, 400)
        self.assertEqual(self.post("stop").status_code, 303)
        self.assertEqual(self.client.post("/family/students/new", data=dict(nickname="Bee", grade_level="grade1",
                         csrf_token=self.token("/family"))).status_code, 403)
        self.post("send")
        code = self.codes[self.email, "consent"]
        self.assertEqual(self.post("grant", code=code, password="wrong").status_code, 400)
        self.query("UPDATE parents SET consent_expires=now() WHERE email=%s", (self.email,))
        self.assertEqual(self.post("grant", code=code, password=self.password).status_code, 400)
        self.post("send")
        with patch("account_mail.deliver", side_effect=OSError):
            result = self.post("grant", code=self.codes[self.email, "consent"], password=self.password)
            self.assertEqual(result.status_code, 503)
        self.assertNotIn("Add student", self.client.get("/family").text)
        self.grant(self.client, self.email, self.password)
        self.assertIn((self.email, "confirmed"), self.codes)
        self.assertEqual(self.post("grant", code=self.codes[self.email, "consent"], password=self.password).status_code, 403)
        self.post("stop")
        events = self.query("""SELECT decision, scope, notice_version FROM consent_events e
                               JOIN parents p ON p.id=e.parent_id WHERE email=%s ORDER BY e.id""", (self.email,))
        self.assertEqual([r["decision"] for r in events], ["decline", "grant", "withdraw"])
        self.assertTrue(all(r["scope"] == privacy.SCOPE and r["notice_version"] == privacy.VERSION for r in events))

    def test_retention_preview_then_apply(self):
        self.register()
        self.client.post("/family/students/new", data=dict(nickname="Bee", grade_level="grade1",
                         csrf_token=self.token("/family")))
        self.post("stop")
        self.query("""UPDATE parents SET withdrawn_at=now()-interval '31 days', reset_hash='expired',
                   reset_expires=now(), consent_expires=now(), consent_hash='old' WHERE email=%s""", (self.email,))
        for label in ("pending", "inactive", "legacy"):
            parent = self.query("""INSERT INTO parents(email,password_hash,pending_signup,created_at,last_login)
                VALUES (%s,'unused',%s,now()-interval '8 days',now()-%s * interval '1 day') RETURNING id""",
                (label+"@example.com", label=="pending", 731 if label=="inactive" else 0))[0]["id"]
            self.query("INSERT INTO families(owner_id,name) VALUES (%s,%s)", (parent,label))
        db.record_quiz_score(1, "grade1", "math", "quiz1", 1, 1, 100)
        runner = self.app.test_cli_runner()
        self.query("DELETE FROM privacy_maintenance")
        preview = runner.invoke(args=["privacy-cleanup"])
        self.assertIn("daily cleanup overdue", privacy.database_issues())
        self.assertEqual(preview.exit_code, 0, preview.exception)
        self.assertIn("pending families: 1", preview.output)
        self.assertIn("inactive families: 1", preview.output)
        self.assertIn("Bee", self.client.get("/family").text)
        self.assertTrue(db.get_quiz_history(1))
        result = runner.invoke(args=["privacy-cleanup", "--apply"])
        self.assertEqual(result.exit_code, 0, result.exception)
        self.assertNotIn(self.email, result.output)
        self.assertNotIn("daily cleanup overdue", privacy.database_issues())
        self.assertFalse(db.get_quiz_history(1))
        self.assertNotIn("Bee", self.client.get("/family").text)
        self.assertTrue(self.query("SELECT 1 FROM parents WHERE email='legacy@example.com'"))
        self.assertFalse(self.query("SELECT 1 FROM parents WHERE email IN ('pending@example.com','inactive@example.com')"))
        self.assertTrue(self.query("SELECT 1 FROM parents WHERE email=%s AND reset_hash IS NULL AND consent_hash IS NULL", (self.email,)))
        self.assertIn("pending families: 0", runner.invoke(args=["privacy-cleanup"]).output)

    def test_restored_data_matches_removal_markers_and_rejects_old_permissions(self):
        self.register()
        self.client.post("/family/students/new", data=dict(nickname="Test", grade_level="grade1",
                         csrf_token=self.token("/family")))
        profile = self.query("""SELECT s.id,s.family_id,s.recovery_id FROM students s
                              JOIN families f ON s.family_id=f.id JOIN parents p ON p.id=f.owner_id
                              WHERE p.email=%s""", (self.email,))[0]
        self.client.post(f"/family/students/{profile['id']}/delete",
                         data=dict(password=self.password, confirmation="DELETE", csrf_token=self.token("/family")))
        # Simulate restoring an old row into the isolated cluster with the newer log present.
        self.query("""INSERT INTO students(username,family_id,recovery_id)
                      VALUES ('restored',%s,%s)""", (profile["family_id"], profile["recovery_id"]))
        runner = self.app.test_cli_runner()
        self.assertIn("1 students", runner.invoke(args=["privacy-reconcile"]).output)
        self.assertNotEqual(runner.invoke(args=["privacy-reconcile", "--apply"]).exit_code, 0)
        self.assertTrue(self.query("SELECT 1 FROM students WHERE username='restored'"))
        with patch.dict(os.environ, ACADEMY_ACCESS="offline-restore"):
            result = runner.invoke(args=["privacy-reconcile", "--apply"])
            self.assertEqual(result.exit_code, 0, result.exception)
        self.assertFalse(self.query("SELECT 1 FROM students WHERE username='restored'"))
        self.assertFalse(self.query("SELECT 1 FROM parents WHERE consent_version IS NOT NULL"))
        self.assertEqual(self.client.get("/family").location, "/login")
        self.assertEqual(self.login().status_code, 400)
