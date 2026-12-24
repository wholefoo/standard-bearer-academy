"""Run with python -m unittest discover -s tests -p test_accounts.py -v."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
import re
import os
from unittest.mock import patch
from uuid import uuid4

from werkzeug.security import check_password_hash

import db
from test_quiz_persistence import IsolatedPostgresTest


class FamilyTestCase(IsolatedPostgresTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from app import app
        cls.app = app
        db.init_db()

    def setUp(self):
        self.enterContext(patch.dict(os.environ, ACADEMY_ACCESS="local", REPLIT_DEPLOYMENT=""))
        self.codes = {}
        def capture(email, purpose, code):
            self.codes[email, purpose] = code
        self.enterContext(patch.dict(self.app.config, MAIL_CAPTURE=capture))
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
        fields = {**self.details, **updates}
        result = client.post("/register", data={**fields, "csrf_token": self.token("/register", client)})
        if result.location != "/verify-email":
            return result
        email = fields["email"].strip().lower()
        result = client.post("/verify-email", data=dict(email=email, password=fields["password"],
                           code=self.codes[email, "verify"], csrf_token=self.token("/verify-email", client)))

        if result.location == "/family":
            self.grant(client, email, fields["password"])
        return result

    def grant(self, client, email, password):
        path = "/family/privacy"
        token = self.token(path, client)
        self.assertEqual(client.post(path, data=dict(decision="send", csrf_token=token)).status_code, 303)
        result = client.post(path, data=dict(decision="grant", csrf_token=token, password=password,
                                            code=self.codes[email, "consent"]))
        self.assertEqual(result.location, "/family")

    def login(self, **updates):
        return self.client.post("/login", data={"email": self.email, "password": self.password,
                                **updates, "csrf_token": self.token("/login")})


class ParentAccountsTest(FamilyTestCase):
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

    def test_password_change_reauthenticates_and_revokes_sessions_and_codes(self):
        self.register()
        first = self.client
        self.client = self.app.test_client()
        self.send_form("/forgot-password", email=self.email)
        code = self.codes[self.email, "reset"]
        self.login()
        new = "a new password in summer"
        fields = dict(current=self.password, password=new, confirm=new)
        for invalid in (dict(current="wrong"), dict(password="tiny", confirm="tiny"),
                        dict(confirm="mismatch"), dict(password=self.password, confirm=self.password)):
            self.assertEqual(self.send_form("/family/password", **(fields | invalid)).status_code, 400)
        self.assertEqual(self.send_form("/family/password", **fields).status_code, 303)
        for client in (first, self.client):
            self.assertEqual(client.get("/family").location, "/login")
        self.assertEqual(self.send_form("/reset-password", email=self.email, code=code,
                                       password=self.password, confirm=self.password).status_code, 400)
        self.assertEqual(self.login().status_code, 400)
        self.assertEqual(self.login(password=new).location, "/family")

    def test_query_parameters_cannot_fake_deletion_confirmation(self):
        page = self.client.get("/login?deleted=1&changed=1&reset=1")
        self.assertNotIn("family account was deleted", page.text)
        self.assertNotIn("password was changed", page.text)

    def test_public_learning_pages_do_not_load_analytics(self):
        for path in ("/", "/dashboard", "/lesson/grade1/math/counting_review", "/quiz/grade1/math", "/privacy"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("googletagmanager", response.text)
            self.assertNotIn("gtag(", response.text)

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


    def send_form(self, path, **fields):
        return self.client.post(path, data=dict(csrf_token=self.token(path), **fields))

    def test_verification_required_resent_and_consumed(self):
        self.assertEqual(self.send_form("/register", **self.details).location, "/verify-email")
        code = self.codes[self.email, "verify"]
        self.assertEqual(self.client.get("/family").location, "/login")
        self.assertEqual(self.login().location, "/verify-email")
        latest = self.codes[self.email, "verify"]
        def verify(value):
            return self.send_form("/verify-email", email=self.email, password=self.password, code=value)
        self.assertEqual(verify(code).status_code, 400)
        self.query("UPDATE parents SET verification_expires=now() WHERE email=%s", (self.email,))
        self.assertEqual(verify(latest).status_code, 400)
        self.login()
        latest = self.codes[self.email, "verify"]
        self.assertEqual(verify(latest).location, "/family")
        self.client = self.app.test_client()
        self.assertEqual(verify(latest).status_code, 400)

    def test_reset_expires_rotates_and_revokes_all_sessions(self):
        self.register()
        first = self.client
        self.client = self.app.test_client()
        self.login()
        second = self.client
        self.client = self.app.test_client()
        new = "winter stars over the field"
        def request_code():
            result = self.send_form("/forgot-password", email=self.email)
            self.assertEqual(result.location, "/reset-password")
            return self.codes[self.email, "reset"]
        def reset(code, password=new):
            return self.send_form("/reset-password", email=self.email, code=code,
                                  password=password, confirm=password)
        self.assertEqual(self.send_form("/forgot-password", email="unknown@example.com").location,
                         "/reset-password")
        self.assertNotIn(("unknown@example.com", "reset"), self.codes)
        old = request_code()
        latest = request_code()
        self.assertEqual(reset(old).status_code, 400)
        self.query("UPDATE parents SET reset_expires=now() WHERE email=%s", (self.email,))
        self.assertEqual(reset(latest).status_code, 400)
        code = request_code()
        self.assertEqual(reset(code, "short").status_code, 400)
        self.assertEqual(first.get("/family").status_code, 200)
        self.assertEqual(reset(code).status_code, 303)
        for client in (first, second, self.client):
            self.assertEqual(client.get("/family").location, "/login")
        self.assertEqual(reset(code).status_code, 400)
        self.assertEqual(self.login().status_code, 400)
        self.assertEqual(self.login(password=new).location, "/family")

    def test_unverified_recovery_and_code_separation(self):
        self.send_form("/register", **self.details)
        self.send_form("/forgot-password", email=self.email)
        code = self.codes[self.email, "reset"]
        self.assertEqual(self.send_form("/verify-email", email=self.email, password=self.password,
                                       code=code).status_code, 400)
        for purpose, status in (("verify", 400), ("reset", 303)):
            response = self.send_form("/reset-password", email=self.email, code=self.codes[self.email, purpose],
                                      password=self.password, confirm=self.password)
            self.assertEqual(response.status_code, status)
        self.assertEqual(self.login().location, "/family")

    def test_mail_failure_retry_and_recovery_limits(self):
        with patch("account_mail.deliver", side_effect=OSError):
            self.assertEqual(self.send_form("/register", **self.details).status_code, 503)
        self.assertEqual(self.login().location, "/verify-email")
        for path in ("/verify-email", "/forgot-password", "/reset-password"):
            self.assertEqual(self.client.post(path, data={**self.details, "code": "a"*16}).status_code, 400)
        for _ in range(10):
            self.assertEqual(self.send_form("/forgot-password", email=self.email).status_code, 303)
        self.assertEqual(self.send_form("/forgot-password", email=self.email).status_code, 429)


class StudentProfilesTest(FamilyTestCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.register().status_code, 303)
        self.a = self.add("Robin")
        self.b = self.add("Aspen")

    def post(self, path, client=None, **fields):
        client = client or self.client
        return client.post(path, data=dict(csrf_token=self.token("/family", client), **fields))

    def test_locked_student_can_learn_but_cannot_manage_family(self):
        csrf = self.token("/family")
        path = f"/family/students/{self.a}"
        self.assertEqual(self.post(path + "/learn").location, "/dashboard?role=student")
        self.assertIn("Robin’s dashboard", self.client.get("/dashboard").text)
        for target in ("/family", "/family/reports", path+"/report", path+"/scores", path+"/edit",
                       "/family/students/new"):
            self.assertEqual(self.client.get(target).location, "/parent/unlock")
        for target in ("/family/clear", path+"/archive", path+"/edit", f"/family/students/{self.b}/select"):
            self.assertEqual(self.client.post(target, data=dict(csrf_token=csrf)).status_code, 403)
        key = self.app.config["SESSION_COOKIE_NAME"]
        original = self.client.get_cookie(key).value
        def unlock(password):
            return self.client.post("/parent/unlock", data=dict(password=password, csrf_token=csrf))
        self.assertEqual(unlock("incorrect").status_code, 400)
        self.assertEqual(unlock(self.password).location, "/family")
        self.assertIn(self.email, self.client.get("/family").text)
        self.client.set_cookie(key, original)
        self.assertEqual(self.client.get("/family").location, "/login")

    def test_parent_timeout_and_legacy_unverified_session(self):
        self.select(self.a)
        self.query("""UPDATE parent_sessions SET parent_until=now()
                      WHERE parent_id=(SELECT id FROM parents WHERE email=%s)""", (self.email,))
        self.assertEqual(self.client.get("/family").location, "/parent/unlock")
        self.assertIn("Robin’s dashboard", self.client.get("/dashboard").text)
        self.query("UPDATE parents SET email_verified_at=NULL WHERE email=%s", (self.email,))
        self.assertNotIn("Robin’s dashboard", self.client.get("/dashboard").text)
        self.assertEqual(self.client.get("/family").location, "/login")
        self.assertEqual(self.login().location, "/verify-email")

    def add(self, nickname):
        response = self.post("/family/students/new", nickname=nickname, grade_level="grade1")
        self.assertEqual(response.status_code, 303)
        return self.query("""SELECT s.id FROM students s JOIN families f ON f.id=s.family_id
                             JOIN parents p ON p.id=f.owner_id WHERE p.email=%s AND s.display_name=%s""",
                          (self.email, nickname))[0]["id"]

    def select(self, student, client=None):
        self.assertEqual(self.post(f"/family/students/{student}/select", client).status_code, 303)

    def quiz(self, client=None):
        from content_loader import load_course, load_quiz
        page = (client or self.client).get("/quiz/grade1/math")
        self.assertEqual(page.status_code, 200)
        self.assertIn("no-store", page.headers["Cache-Control"])
        selection = re.search(r"selection: '([^']+)'", page.text)[1]
        quiz_id = load_course("grade1", "math")["quiz_id"]
        questions = load_quiz("grade1", "math", quiz_id)["questions"]
        return dict(grade="grade1", subject="math", quiz_id=quiz_id, selection=selection,
                    attempt_id=str(uuid4()), answers={str(q["id"]): q["correct"] for q in questions})

    def submit(self, body, client=None):
        response = (client or self.client).post("/api/quiz/submit", json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["percentage"], 100)
        return response.json

    def test_profile_validation_edit_and_reinitialization(self):
        path = f"/family/students/{self.a}/edit"
        for name, grade in [("  ", "grade1"), ("roBIN", "grade1"), ("Nick", "unknown"),
                            ("a@example.com", "grade1")]:
            self.assertEqual(self.post("/family/students/new", nickname=name,
                                       grade_level=grade).status_code, 400)
        self.assertEqual(self.post(path, nickname="Sky", grade_level="grade4").status_code, 303)
        db.init_db()
        self.assertIn("Sky · 4th Grade", self.client.get("/family").text)
        self.assertEqual(self.client.post(path, data={"nickname": "Other"}).status_code, 400)
        self.assertEqual(self.client.post(f"/family/students/{self.a}/select").status_code, 400)

    def test_cross_family_access_and_tampering(self):
        other = self.app.test_client()
        self.assertEqual(self.register(other, email="peer@example.com").status_code, 303)
        path = f"/family/students/{self.a}/"
        for action in ("select", "learn", "archive", "restore", "edit"):
            self.assertEqual(self.post(path + action, other, nickname="Wrong", grade_level="grade2").status_code, 404)
        for action in ("scores", "edit"):
            self.assertEqual(other.get(path + action).status_code, 404)
        self.assertNotIn("Robin", other.get("/family").text)
        self.select(self.a)
        attempt = self.quiz()
        self.assertFalse(self.submit(attempt, other)["saved"])
        response = self.client.post("/api/quiz/submit", json={**attempt, "student_id": self.b})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(db.get_quiz_history(self.a))
        self.assertFalse(db.get_quiz_history(self.b))

    def test_manage_requires_parent_password_csrf_and_confirmation(self):
        path = f"/family/students/{self.a}"
        targets = ["/family/delete", "/family/password", path+"/delete", path+"/export"]
        fields = dict(password=self.password, confirmation="DELETE", current=self.password, confirm=self.password)
        for target in targets:
            self.assertEqual(self.client.get(target).status_code, 200)
            self.assertEqual(self.client.post(target, data=fields).status_code, 400)
            self.assertEqual(self.post(target, password="wrong", confirmation="DELETE").status_code, 400)
            if target.endswith("/delete"):
                self.assertEqual(self.post(target, password=self.password, confirmation="yes").status_code, 400)
        self.post(path+"/learn")
        csrf = self.token("/parent/unlock")
        for target in targets:
            self.assertEqual(self.client.get(target).location, "/parent/unlock")
            self.assertEqual(self.client.post(target, data=dict(csrf_token=csrf, **fields)).status_code, 403)

    def test_export_includes_archived_history_and_excludes_other_students(self):
        path = f"/family/students/{self.a}"
        self.select(self.a)
        db.record_completed_lesson(self.a, "grade1", "math", "counting_review")
        self.submit(self.quiz())
        self.submit(self.quiz())
        self.post(path+"/archive")
        other = self.app.test_client()
        self.register(other, email="private@example.com")
        for action in ("/export", "/delete"):
            self.assertEqual(other.get(path+action).status_code, 404)
            self.assertEqual(self.post(path+action, other, password=self.password, confirmation="DELETE").status_code, 404)
        response = self.post(path+"/export", password=self.password)
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(response.json["student"]["archived"])
        self.assertEqual(response.json["student"]["display_name"], "Robin")
        self.assertEqual(response.json["completed_lessons"][0]["lesson_id"], "counting_review")
        self.assertEqual(len(response.json["quiz_scores"]), 2)
        self.assertTrue(response.json["quiz_scores"][0]["answers"])
        self.assertTrue(response.json["quiz_scores"][0]["results"])
        for secret in ("Aspen", self.email, "token_hash", "password_hash", "selection_key"):
            self.assertNotIn(secret, response.text)

    def test_withdrawal_blocks_every_device_and_stale_attempts_but_preserves_parent_rights(self):
        other = self.app.test_client()
        other.post("/login", data=dict(email=self.email, password=self.password, csrf_token=self.token("/login", other)))
        self.select(self.a, other)
        self.select(self.b)
        attempt = self.quiz(other)
        lesson = self.lesson_form(self.first_lesson)
        path = f"/family/students/{self.a}"
        with patch("privacy.VERSION", "new-notice"):
            self.assertFalse(self.submit(attempt, other)["saved"])
            self.assertEqual(self.post(path+"/select").status_code, 403)
        with patch.dict(os.environ, ACADEMY_ACCESS="closed"):
            self.assertFalse(self.submit(attempt, other)["saved"])
            self.assertEqual(self.post("/family/privacy", decision="stop").status_code, 303)
            self.assertEqual(self.post(path+"/export", password=self.password).status_code, 200)
        self.assertEqual(self.client.post(self.first_lesson+"/complete", data=lesson).status_code, 409)
        self.assertEqual(self.quiz(other)["selection"], "practice")
        self.assertFalse(self.submit(attempt, other)["saved"])
        self.assertEqual(self.post(path+"/learn").status_code, 403)
        self.assertEqual(self.post(path+"/delete", password=self.password, confirmation="DELETE").status_code, 303)

    def test_delete_selected_student_preserves_sibling_and_blocks_stale_saves(self):
        other = self.app.test_client()
        other.post("/login", data=dict(email=self.email, password=self.password, csrf_token=self.token("/login", other)))
        for student in (self.b, self.a):
            self.select(student)
            self.submit(self.quiz())
            db.record_completed_lesson(student, "grade1", "math", "counting_review")
        self.select(self.a, other)
        stale = self.quiz(other)
        path = f"/family/students/{self.a}"
        self.assertEqual(self.post(path+"/delete", password=self.password, confirmation="DELETE").location, "/family")
        self.assertEqual(self.client.get(path+"/export").status_code, 404)
        self.assertFalse(self.submit(stale, other)["saved"])
        for client in (self.client, other):
            self.assertEqual(self.quiz(client)["selection"], "practice")
        for table in ("quiz_scores", "completed_lessons"):
            rows = self.query(f"SELECT student_id FROM {table} WHERE student_id IN (%s,%s)", (self.a, self.b))
            self.assertEqual(rows, [{"student_id": self.b}])

    def test_delete_family_rolls_back_then_removes_only_its_records(self):
        other = self.app.test_client()
        self.register(other, email="survivor@example.com", family="Survivor")
        for student in (self.a, self.b):
            self.select(student)
            self.submit(self.quiz())
            db.record_completed_lesson(student, "grade1", "math", "counting_review")
        self.post(f"/family/students/{self.a}/archive")
        owner = self.query("SELECT id FROM parents WHERE email=%s", (self.email,))[0]["id"]
        fields = dict(password=self.password, confirmation="DELETE")
        import family_data
        import psycopg2
        def fail_after_students(*args):
            family_data.delete_students(args[0], args[1]["id"])
            raise psycopg2.DatabaseError()
        with patch("family_data.delete_family", side_effect=fail_after_students):
            self.assertEqual(self.post("/family/delete", **fields).status_code, 503)
        self.assertIn("Robin", self.client.get("/family").text)
        self.assertTrue(db.get_quiz_history(self.a))
        self.assertEqual(self.post("/family/delete", **fields).status_code, 303)
        self.assertEqual(self.client.get("/family").location, "/login")
        self.assertEqual(self.login().status_code, 400)
        for table, key in (("parents", "id"), ("families", "owner_id"), ("parent_sessions", "parent_id")):
            self.assertFalse(self.query(f"SELECT 1 FROM {table} WHERE {key}=%s", (owner,)))
        for table, key in (("students", "id"), ("completed_lessons", "student_id"), ("quiz_scores", "student_id")):
            self.assertFalse(self.query(f"SELECT 1 FROM {table} WHERE {key} IN (%s,%s)", (self.a, self.b)))
        self.assertIn("Survivor", other.get("/family").text)
        self.assertTrue(self.query("SELECT 1 FROM students WHERE id=1"))

    def test_switching_and_retries_keep_separate_history(self):
        self.select(self.a)
        first = self.quiz()
        self.assertTrue(self.submit(first)["saved"])
        self.assertTrue(self.submit(first)["saved"])
        self.assertTrue(self.submit(self.quiz())["saved"])
        stale = self.quiz()
        self.select(self.b)
        for attempt in (stale, first):
            result = self.submit(attempt)
            self.assertFalse(result["saved"])
            self.assertEqual(result["save_reason"], "selection_changed")
        self.assertTrue(self.submit(self.quiz())["saved"])
        self.select(self.a)
        self.assertFalse(self.submit(stale)["saved"])
        self.assertEqual(len(db.get_quiz_history(self.a)), 2)
        self.assertEqual(len(db.get_quiz_history(self.b)), 1)
        history = self.client.get(f"/family/students/{self.a}/scores")
        self.assertEqual(history.text.count("8 of 8 correct"), 2)

    def test_selection_is_per_session_and_archive_is_reversible(self):
        other = self.app.test_client()
        other.post("/login", data={"email":self.email, "password":self.password,
                                  "csrf_token":self.token("/login", other)})
        self.select(self.a)
        self.assertEqual(self.quiz(other)["selection"], "practice")
        self.select(self.a, other)
        self.assertTrue(self.submit(self.quiz())["saved"])
        older = self.quiz(other)
        path = f"/family/students/{self.a}/"
        self.assertEqual(self.post(path+"archive").status_code, 303)
        self.assertEqual(self.post(path+"select").status_code, 404)
        for client in (self.client, other):
            self.assertEqual(self.quiz(client)["selection"], "practice")
        self.assertEqual(self.post(path+"restore").status_code, 303)
        self.select(self.a, other)
        self.assertFalse(self.submit(older, other)["saved"])
        self.assertEqual(len(db.get_quiz_history(self.a)), 1)

    def test_practice_logout_and_guest_history_remain_separate(self):
        guest = self.app.test_client()
        before = db.get_quiz_history(1)
        self.assertFalse(self.submit(self.quiz(guest), guest)["saved"])
        self.assertEqual(self.submit(self.quiz())["save_reason"], "practice")
        self.select(self.a)
        attempt = self.quiz()
        self.assertEqual(self.post("/family/clear").status_code, 303)
        self.assertFalse(self.submit(attempt)["saved"])
        self.select(self.b)
        attempt = self.quiz()
        self.post("/logout")
        self.assertFalse(self.submit(attempt)["saved"])
        self.assertEqual(self.login().status_code, 303)
        self.assertEqual(self.quiz()["selection"], "practice")
        self.assertEqual(db.get_quiz_history(1), before)
        self.assertFalse(db.get_quiz_history(self.b))

    def test_expired_session_and_database_failure_never_use_guest(self):
        self.select(self.a)
        attempt = self.quiz()
        with patch("db.get_db", side_effect=ConnectionError):
            self.assertFalse(self.submit(attempt)["saved"])
            self.assertEqual(self.quiz()["selection"], "practice")
        self.assertTrue(self.submit(attempt)["saved"])
        self.query("""UPDATE parent_sessions SET expires_at=now() - interval '1 second'
                      WHERE parent_id=(SELECT id FROM parents WHERE email=%s)""", (self.email,))
        self.assertFalse(self.submit(self.quiz() | {"selection": attempt["selection"]})["saved"])
        self.assertEqual(len(db.get_quiz_history(self.a)), 1)

    first_lesson = "/lesson/grade1/math/counting_review"
    secondary = "/lesson/grade9/civics/1_1"

    def lesson_form(self, path):
        page = self.client.get(path)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Mark lesson complete", page.text)
        self.assertIn("no-store", page.headers["Cache-Control"])
        return {name: re.search(fr'name="{name}"[^>]*value="([^"]+)"', page.text)[1]
                for name in ("selection", "csrf_token")}

    def test_both_lesson_formats_and_repeated_completion(self):
        self.select(self.a)
        for path, unit in [(self.first_lesson, "addition_subtraction"), (self.secondary, "unit1")]:
            with self.subTest(path=path):
                form = self.lesson_form(path)
                complete = path + "/complete"
                result = self.client.post(complete, data=form, headers={"Accept": "application/json"})
                self.assertEqual(result.json, {"completed": True})
                records = db.get_student_progress(self.a)
                self.assertEqual(records[0]["unit"], unit)
                result = self.client.post(complete, data=form)
                self.assertEqual(result.status_code, 303)
                self.assertEqual(db.get_student_progress(self.a), records)
                page = self.client.get(path)
                self.assertIn("✓ Lesson completed", page.text)
                self.assertNotIn("Mark lesson complete", page.text)
        self.assertEqual(len(db.get_student_progress(self.a)), 2)
        course = self.client.get("/course/grade1/math")
        self.assertEqual(course.text.count("✓ Completed"), 1)
        self.assertIn("1 of 6 lessons completed · 17%", course.text)
        self.assertIn("1 of 4 lessons completed · 25%", self.client.get("/course/grade9/civics").text)

    def test_concurrent_lesson_completion_counts_once(self):
        self.select(self.a)
        form = self.lesson_form(self.first_lesson)
        cookie = self.app.config["SESSION_COOKIE_NAME"]
        value = self.client.get_cookie(cookie).value
        barrier = Barrier(2)

        def complete():
            client = self.app.test_client()
            client.set_cookie(cookie, value)
            barrier.wait(timeout=10)
            return client.post(self.first_lesson + "/complete", data=form).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(complete) for _ in range(2)]
            self.assertEqual([job.result(timeout=20) for job in jobs], [303, 303])
        self.assertEqual(len(db.get_student_progress(self.a)), 1)

    def test_lesson_rejects_stale_tabs_forgery_and_missing_lessons(self):
        complete = self.first_lesson + "/complete"
        self.assertEqual(self.app.test_client().post(complete).status_code, 401)
        self.assertNotIn("Mark lesson complete", self.client.get(self.first_lesson).text)
        self.select(self.a)
        form = self.lesson_form(self.first_lesson)
        self.assertEqual(self.client.post(complete, data={"selection": form["selection"]}).status_code, 400)
        self.assertEqual(self.client.post("/lesson/grade1/math/math_quiz/complete", data=form).status_code, 404)
        self.select(self.b)
        self.assertEqual(self.client.post(complete, data=form).status_code, 409)
        self.select(self.a)
        self.assertEqual(self.client.post(complete, data=form).status_code, 409)
        other = self.app.test_client()
        self.register(other, email="another@example.com")
        self.assertEqual(self.post(complete, other, selection=form["selection"]).status_code, 409)
        self.assertFalse(db.get_student_progress(self.a))
        self.assertFalse(db.get_student_progress(self.b))
        self.assertFalse(db.get_student_progress(1))

    def test_dashboard_uses_selected_student_and_first_unfinished_lesson(self):
        self.select(self.a)
        self.assertIn("Ready for your first lesson?", self.client.get("/dashboard").text)
        db.record_completed_lesson(self.a, "grade1", "math", "addition_basics")
        db.record_completed_lesson(self.a, "grade1", "math", "retired_lesson")
        db.record_completed_lesson(self.a, "grade9", "civics", "1_1")
        self.assertTrue(self.submit(self.quiz())["saved"])
        page = self.client.get("/dashboard?role=student")
        self.assertIn("no-store", page.headers["Cache-Control"])
        self.assertIn("Robin’s dashboard", page.text)
        self.assertIn("2 lessons completed", page.text)
        self.assertIn("1 of 6 lessons completed", page.text)
        self.assertIn("1 of 4 lessons completed", page.text)
        self.assertIn("8 of 8 correct · 100%", page.text)
        self.assertIn('class="resume-link" href="/lesson/grade9/civics/1_2"', page.text)
        self.assertIn('href="/lesson/grade1/math/counting_review">Continue', page.text)
        self.select(self.b)
        page = self.client.get(f"/dashboard?role=student&student_id={self.a}")
        self.assertIn("Aspen’s dashboard", page.text)
        self.assertIn("Ready for your first lesson?", page.text)
        self.assertNotIn("Robin", page.text)
        self.assertNotIn("8 of 8 correct", page.text)
        self.assertNotIn("✓ Completed", self.client.get("/course/grade1/math").text)
        self.assertIn("Mark lesson complete", self.client.get(self.first_lesson).text)

    def test_dashboard_complete_course_and_recent_retakes(self):
        from content_loader import get_all_lessons_for_course
        self.select(self.a)
        lessons, _ = get_all_lessons_for_course("grade1", "math")
        for item in lessons:
            db.record_completed_lesson(self.a, "grade1", "math", item["id"])
        for score in range(6):
            db.record_quiz_score(self.a, "grade1", "math", "math_quiz", score, 10, score*10)
        page = self.client.get("/dashboard")
        self.assertIn("6 of 6 lessons completed", page.text)
        self.assertIn("✓ All lessons completed", page.text)
        self.assertIn("100%", page.text)
        self.assertEqual(page.text.count('class="attempt-row"'), 5)
        self.assertIn("6 quiz attempts", page.text)
        self.assertNotIn("0 of 10 correct", page.text)
        self.assertIn(f'href="/family/students/{self.a}/scores"', page.text)

    def test_progress_outage_does_not_claim_success_or_hide_lessons(self):
        self.select(self.a)
        form = self.lesson_form(self.first_lesson)
        with patch("db.get_db", side_effect=ConnectionError):
            self.assertEqual(self.client.post(self.first_lesson + "/complete", data=form).status_code, 503)
            for path in (self.first_lesson, "/dashboard", "/course/grade1/math"):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn("unavailable", response.text)
                self.assertNotIn("Lesson completed", response.text)
        self.assertFalse(db.get_student_progress(self.a))
        self.assertEqual(self.client.post(self.first_lesson + "/complete", data=form).status_code, 303)

    def test_report_totals_include_retakes_without_join_duplicates(self):
        self.select(self.a)
        db.record_completed_lesson(self.a, "grade1", "math", "counting_review")
        db.record_completed_lesson(self.a, "grade1", "math", "addition_basics")
        for student, score in [(self.a, 7), (self.a, 8), (self.b, 0), (1, 8)]:
            db.record_quiz_score(student, "grade1", "math", "math_quiz",
                                 score, 8, round(score / 8 * 100))
        overview = self.client.get("/family/reports")
        self.assertEqual(overview.status_code, 200)
        self.assertIn("<dt>Lessons completed</dt><dd>2</dd>", overview.text)
        self.assertIn("<dt>Quiz attempts</dt><dd>3</dd>", overview.text)
        self.assertIn("<dt>Quiz average</dt><dd>62.7%</dd>", overview.text)
        self.assertIn("<dt>Quiz average</dt><dd>0.0%</dd>", overview.text)
        self.assertIn("no-store", overview.headers["Cache-Control"])
        self.assertNotIn("googletagmanager", overview.text)
        report = self.client.get(f"/family/students/{self.a}/report")
        self.assertEqual(report.status_code, 200)
        self.assertIn("2 of 6 lessons · 33%", report.text)
        self.assertIn("Mathematics · 2 attempts", report.text)
        self.assertIn("<strong>94.0%</strong>", report.text)
        self.assertIn("Quiz · 7 of 8 · 88%", report.text)
        self.assertIn("Quiz · 8 of 8 · 100%", report.text)
        self.assertIn("Putting Together", report.text)
        self.assertNotIn("Aspen", report.text)
        self.client.get(f"/family/students/{self.b}/report")
        self.assertIn("Robin’s dashboard", self.client.get("/dashboard").text)

    def test_report_dates_and_undated_activity(self):
        path = f"/family/students/{self.a}/report"
        for day, score in [(None, 1), ("2026-04-01 00:00", 2),
                           ("2026-04-01 23:59:59.999999", 3), ("2026-04-02 00:00", 4)]:
            self.query("""INSERT INTO quiz_scores
                          (student_id,grade,subject,quiz_id,score,total,percentage,completed_at)
                          VALUES (%s,'grade1','math','math_quiz',%s,10,%s,%s)""",
                       (self.a, score, score * 10, day))
        self.assertIn("Undated", self.client.get(path).text)
        filters = "?start=2026-04-01&end=2026-04-01"
        for page in (path, "/family/reports"):
            result = self.client.get(page + filters)
            self.assertEqual(result.status_code, 200)
            self.assertIn("<dt>Quiz attempts</dt><dd>2</dd>", result.text)
            self.assertIn("<dt>Quiz average</dt><dd>25.0%</dd>", result.text)
            self.assertNotIn("Undated", result.text)
            self.assertIn("start=2026-04-01", result.text)
            self.assertIn("end=2026-04-01", result.text)
            for invalid in ("?start=2026-02-30", "?end=tomorrow", "?start=2026-04-02&end=2026-04-01"):
                self.assertEqual(self.client.get(page + invalid).status_code, 400)
        self.assertIn("No saved lessons", self.client.get(path + "?end=2026-03-31").text)
        self.assertIn("Quiz · 4 of 10", self.client.get(path + "?start=2026-04-02").text)

    def test_family_reports_authorization_and_archive(self):
        path = f"/family/students/{self.a}/report"
        other = self.app.test_client()
        for route in (path, "/family/reports"):
            self.assertEqual(other.get(route).location, "/login")
        self.assertEqual(self.register(other, email="reports@example.com", family=" Cedar ").status_code, 303)
        self.assertIn("No student profiles", other.get("/family/reports").text)
        self.assertNotIn("Robin", other.get(f"/family/reports?student_id={self.a}").text)
        for url in (path, path + "?start=bad", "/family/students/1/report"):
            self.assertEqual(other.get(url).status_code, 404)
        db.record_completed_lesson(self.a, "grade1", "math", "counting_review")
        self.post(f"/family/students/{self.a}/archive")
        self.assertIn("Archived", self.client.get("/family/reports").text)
        report = self.client.get(path)
        self.assertIn("Archived", report.text)
        self.assertIn("1 of 6 lessons", report.text)
        self.assertIn("no-store", report.headers["Cache-Control"])
        self.post("/logout")
        self.assertEqual(self.client.get(path).location, "/login")

    def test_report_empty_state_retired_content_and_storage_outage(self):
        path = f"/family/students/{self.a}/report"
        self.assertIn("No saved lessons or quizzes", self.client.get(path).text)
        self.assertIn("No activity for this period", self.client.get("/family/reports").text)
        db.record_completed_lesson(self.a, "old_grade", "old_course", "archived_item")
        self.assertIn("archived_item", self.client.get(path).text)
        with patch("db.get_db", side_effect=ConnectionError):
            for route in (path, "/family/reports"):
                self.assertEqual(self.client.get(route).status_code, 503)
