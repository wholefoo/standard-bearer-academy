"""Run with python -m unittest discover -s tests -p test_accounts.py -v."""
from contextlib import closing
import re
from unittest.mock import patch
from uuid import uuid4

from werkzeug.security import check_password_hash

import db
from test_quiz_persistence import IsolatedPostgresTest


class ParentAccountsTest(IsolatedPostgresTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from app import app
        cls.app = app
        db.init_db()

    def setUp(self):
        self.client = self.app.test_client()
        self.email = f"parent-{uuid4().hex}@example.com"
        self.password = "a small orchard after rain"
        self.details = dict(email=self.email, family="Orchard House",
                            password=self.password, confirm=self.password)

    def query(self, sql, params=()):
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []

    def token(self, path, client=None):
        response = (client or self.client).get(path)
        self.assertEqual(response.status_code, 200)
        return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.text)[1]

    def register(self, client=None, **updates):
        client = client or self.client
        return client.post("/register", data={**self.details, **updates,
                           "csrf_token": self.token("/register", client)})

    def login(self, **updates):
        return self.client.post("/login", data={"email": self.email, "password": self.password,
                                **updates, "csrf_token": self.token("/login")})

    def test_register_sign_out_and_return(self):
        result = self.register(email=self.email.upper())
        self.assertEqual((result.status_code, result.location), (303, "/family"))
        cookie = result.headers["Set-Cookie"]
        for flag in ("Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(flag, cookie)
        page = self.client.get("/family")
        self.assertIn("Orchard House", page.text)
        self.assertIn(self.email, page.text)
        self.assertNotIn("googletagmanager", page.text)
        self.assertIn("no-store", page.headers["Cache-Control"])
        stored = self.query("SELECT password_hash FROM parents WHERE email=%s", (self.email,))[0]
        self.assertTrue(check_password_hash(stored["password_hash"], self.password))
        self.assertNotIn(self.password, stored["password_hash"])
        key = self.app.config["SESSION_COOKIE_NAME"]
        previous = self.client.get_cookie(key).value
        result = self.client.post("/logout", data={"csrf_token": self.token("/family")})
        self.assertEqual(result.status_code, 303)
        self.client.set_cookie(key, previous)
        self.assertEqual(self.client.get("/family").location, "/login")
        db.init_db()
        self.assertEqual(self.login().location, "/family")
        self.assertNotEqual(self.client.get_cookie(key).value, previous)
        self.assertIn("Orchard House", self.client.get("/family").text)

    def test_duplicate_email_and_wrong_password(self):
        self.assertEqual(self.register().status_code, 303)
        self.client = self.app.test_client()
        duplicate = self.register(email="  " + self.email.upper() + "  ", family="Impostor")
        self.assertEqual(duplicate.status_code, 400)
        self.assertNotIn(self.password, duplicate.text)
        wrong = self.login(password="incorrect")
        unknown = self.login(email="nobody@example.com")
        for response in (wrong, unknown):
            self.assertEqual(response.status_code, 400)
            self.assertIn("Check your email and password", response.text)
        self.assertEqual(self.client.get("/family").location, "/login")
        self.assertEqual(self.login().status_code, 303)
        self.assertNotIn("Impostor", self.client.get("/family").text)

    def test_parent_cannot_select_someone_elses_family(self):
        other = self.app.test_client()
        other_email = "other@example.com"
        self.assertEqual(self.register().status_code, 303)
        self.assertEqual(self.register(other, email=other_email, family="Maple Farm").status_code, 303)
        row = self.query("SELECT id,owner_id FROM families WHERE name='Maple Farm'")[0]
        page = self.client.get(f"/family?role=parent&family_id={row['id']}&parent_id={row['owner_id']}")
        self.assertIn(self.email, page.text)
        self.assertNotIn(other_email, page.text)
        self.assertNotIn(self.email, other.get("/family").text)
        self.assertEqual(self.query("SELECT username FROM students"), [{"username": "default"}])

    def test_guest_and_expired_session_require_sign_in(self):
        self.assertEqual(self.client.get("/dashboard?role=parent").status_code, 200)
        self.assertEqual(self.client.get("/family").location, "/login")
        self.assertEqual(self.register().status_code, 303)
        self.query("""UPDATE parent_sessions SET expires_at=now() - interval '1 second'
                      WHERE parent_id=(SELECT id FROM parents WHERE email=%s)""", (self.email,))
        self.assertEqual(self.client.get("/family").location, "/login")

    def test_csrf_required_for_account_changes(self):
        for path in ("/register", "/login"):
            self.assertEqual(self.client.post(path, data=self.details).status_code, 400)
        self.assertEqual(self.register().status_code, 303)
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.client.post("/logout").status_code, 400)
        self.assertIn(self.email, self.client.get("/family").text)

    def test_invalid_registration(self):
        for invalid in (dict(family="  "), dict(family="a\x00b"), dict(family="f"*81), dict(email="bad"),
                        dict(password="tiny", confirm="tiny"), dict(confirm="different")):
            with self.subTest(fields=list(invalid)):
                self.assertEqual(self.register(**invalid).status_code, 400)
        self.assertFalse(self.query("SELECT id FROM parents WHERE email=%s", (self.email,)))

    def test_transaction_rolls_back_when_family_creation_fails(self):
        self.query("ALTER TABLE families ADD CONSTRAINT reject_test CHECK (name <> 'Rejected')")
        try:
            self.assertEqual(self.register(family="Rejected").status_code, 503)
            self.assertFalse(self.query("SELECT id FROM parents WHERE email=%s", (self.email,)))
        finally:
            self.query("ALTER TABLE families DROP CONSTRAINT reject_test")

    def test_throttle_expires(self):
        with patch("accounts.check_password_hash", return_value=False) as check:
            for _ in range(10):
                self.assertEqual(self.login().status_code, 400)
            self.assertEqual(self.login().status_code, 429)
            self.assertEqual(check.call_count, 10)
            self.query("UPDATE auth_limits SET expires_at=now()")
            self.assertEqual(self.login().status_code, 400)

    def test_logout_clears_local_cookie_during_outage(self):
        self.assertEqual(self.register().status_code, 303)
        token = self.token("/family")
        with patch("db.get_db", side_effect=ConnectionError):
            result = self.client.post("/logout", data={"csrf_token": token})
            self.assertEqual(result.status_code, 503)
            self.assertIn("browser has been signed out", result.text)
        self.assertEqual(self.client.get("/family").location, "/login")

    def test_public_lessons_available_during_account_outage(self):
        with patch("db.get_db", side_effect=ConnectionError):
            self.assertEqual(self.login().status_code, 503)
            self.assertEqual(self.client.get("/lesson/grade1/math/counting_review").status_code, 200)
