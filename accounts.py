"""Parent accounts. Public dashboard roles never grant access to family data."""
from contextlib import closing, contextmanager
from functools import wraps
from hashlib import sha256
import hmac
import secrets

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
import psycopg2
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms import EmailField, PasswordField, SelectField, StringField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp

import account_mail
import db
import family_data
import privacy
from reports import family_report, report_dates, student_report

accounts = Blueprint("accounts", __name__)
HASH_METHOD = "pbkdf2:sha256:1000000"
# Unknown emails go through the same password check as existing accounts.
DUMMY_HASH = generate_password_hash(secrets.token_hex(), method=HASH_METHOD)


def clean(value):
    return (value or "").strip()


class EmailForm(FlaskForm):
    email = EmailField("Parent email", filters=[clean, str.lower], validators=[
        DataRequired(), Length(max=254), Email(allow_smtputf8=False)])


class LoginForm(EmailForm):
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])


class RegistrationForm(LoginForm):
    family = StringField("Family name", filters=[clean], validators=[
        DataRequired(), Length(max=80),
        Regexp(r"^[^\x00-\x1f\x7f]+$", message="Use a single line for the family name.")])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=15, max=128)])
    confirm = PasswordField("Confirm password", validators=[
        DataRequired(), EqualTo("password", message="The passwords must match.")])


@contextmanager
def transaction():
    with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
        yield cur


def allow_attempt(email, scope="access"):
    """Bound password work across workers without keeping raw addresses in counters."""
    with transaction() as cur:
        cur.execute("DELETE FROM auth_limits WHERE expires_at <= now()")
        for key, limit in (("ip:" + (request.remote_addr or ""), 100), ("email:" + email, 10)):
            bucket = hmac.digest(current_app.secret_key.encode(), (scope + ":" + key).encode(), "sha256").hex()
            cur.execute("""
                INSERT INTO auth_limits VALUES (%s, 1, now() + interval '10 minutes')
                ON CONFLICT (bucket) DO UPDATE SET attempts = auth_limits.attempts + 1
                RETURNING attempts
            """, (bucket,))
            if cur.fetchone()["attempts"] > limit:
                return False
    return True


def token_hash(token):
    return sha256(token.encode()).hexdigest()


def code_digest(email, purpose, code):
    value = f"{purpose}:{email}:{code}".encode()
    return hmac.digest(current_app.secret_key.encode(), value, "sha256").hex()


def send_code(email, purpose, password_hash=None):
    code = secrets.token_hex(8)
    digest = code_digest(email, purpose, code)
    with transaction() as cur:
        if purpose == "verify":
            cur.execute("""
                UPDATE parents SET verification_hash=%s, verification_expires=now()+interval '15 minutes'
                WHERE email=%s AND password_hash=%s AND email_verified_at IS NULL
            """, (digest, email, password_hash))
        else:
            cur.execute("""
                UPDATE parents SET reset_hash=%s, reset_expires=now()+interval '15 minutes'
                WHERE email=%s
            """, (digest, email))
        matched = cur.rowcount
    if matched:
        try:
            account_mail.deliver(email, purpose, code)
        except (OSError, ValueError, KeyError) as error:
            current_app.logger.warning("Account mail failed (%s)", type(error).__name__)
            return False
    return True


def start_session(cur, parent_id):
    token = secrets.token_urlsafe(32)
    cur.execute("UPDATE parents SET last_login=now(), pending_signup=false WHERE id=%s", (parent_id,))
    cur.execute("DELETE FROM parent_sessions WHERE expires_at <= now()")
    cur.execute("""
        INSERT INTO parent_sessions (token_hash, parent_id, expires_at, parent_until)
        VALUES (%s, %s, now() + %s, now() + interval '15 minutes')
    """, (token_hash(token), parent_id, current_app.permanent_session_lifetime))
    session.clear()
    session.permanent = True
    session["parent_token"] = token
    return redirect("/family", code=303)


def authenticate(form, registering):
    email, password = form.email.data, form.password.data
    if registering:
        password_hash = generate_password_hash(password, method=HASH_METHOD)
        with transaction() as cur:
            cur.execute("""
                INSERT INTO parents (email, password_hash, pending_signup) VALUES (%s, %s, true)
                ON CONFLICT (email) DO NOTHING RETURNING id
            """, (email, password_hash))
            parent = cur.fetchone()
            if not parent:
                return None
            cur.execute("INSERT INTO families (owner_id, name) VALUES (%s, %s)",
                        (parent["id"], form.family.data))
    else:
        with transaction() as cur:
            cur.execute("SELECT password_hash FROM parents WHERE email=%s", (email,))
            parent = cur.fetchone()
        password_hash = parent["password_hash"] if parent else DUMMY_HASH
        if not check_password_hash(password_hash, password) or not parent:
            return None
        with transaction() as cur:
            # Serialize session creation with password recovery.
            cur.execute("""SELECT id, email_verified_at FROM parents
                           WHERE email=%s AND password_hash=%s FOR UPDATE""", (email, password_hash))
            parent = cur.fetchone()
            if not parent:
                return None
            if parent["email_verified_at"]:
                return start_session(cur, parent["id"])
    if not account_mail.configured() or not send_code(email, "verify", password_hash):
        return mail_error()
    return redirect("/verify-email", code=303)


class CodeForm(EmailForm):
    code = PasswordField("Email code", filters=[clean, str.lower], validators=[
        DataRequired(), Regexp(r"^[0-9a-f]{16}$", message="Enter the 16 characters from your email.")])


class ResetForm(CodeForm):
    password = PasswordField("New password", validators=[DataRequired(), Length(min=15, max=128)])
    confirm = PasswordField("Confirm new password", validators=[DataRequired(), EqualTo("password")])


class VerifyForm(CodeForm):
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])


def redeem(form, reset):
    email = form.email.data
    digest = code_digest(email, "reset" if reset else "verify", form.code.data)
    if reset:
        new_hash = generate_password_hash(form.password.data, method=HASH_METHOD)
        with transaction() as cur:
            cur.execute("""
                UPDATE parents SET password_hash=%s, consent_hash=NULL, consent_expires=NULL, pending_signup=false, reset_hash=NULL, reset_expires=NULL,
                    verification_hash=NULL, verification_expires=NULL,
                    email_verified_at=COALESCE(email_verified_at, now())
                WHERE email=%s AND reset_hash=%s AND reset_expires > now() RETURNING id
            """, (new_hash, email, digest))
            parent = cur.fetchone()
            if parent:
                cur.execute("DELETE FROM parent_sessions WHERE parent_id=%s", (parent["id"],))
                session.clear()
                flash("Your password has been reset. Sign in with your new password.")
                return redirect("/login", code=303)
    else:
        with transaction() as cur:
            cur.execute("""SELECT id, password_hash FROM parents WHERE email=%s
                           AND verification_hash=%s AND verification_expires > now()
                           AND email_verified_at IS NULL FOR UPDATE""", (email, digest))
            parent = cur.fetchone()
            if parent and check_password_hash(parent["password_hash"], form.password.data):
                cur.execute("""UPDATE parents SET email_verified_at=now(), verification_hash=NULL,
                               verification_expires=NULL, reset_hash=NULL, reset_expires=NULL
                               WHERE id=%s""", (parent["id"],))
                cur.execute("DELETE FROM parent_sessions WHERE parent_id=%s", (parent["id"],))
                return start_session(cur, parent["id"])


def mail_error():
    return render_template("account.html", page="mail_error"), 503


@accounts.route("/forgot-password", methods=["GET", "POST"], defaults={"page": "forgot"})
@accounts.route("/reset-password", methods=["GET", "POST"], defaults={"page": "reset"})
@accounts.route("/verify-email", methods=["GET", "POST"], defaults={"page": "verify"})
def email_access(page):
    if session.get("parent_token"):
        return redirect("/family")
    form = {"forgot": EmailForm, "reset": ResetForm, "verify": VerifyForm}[page]()
    if not form.validate_on_submit():
        return render_template("account.html", page=page, form=form), 400 if form.errors else 200
    if not allow_attempt(form.email.data, page):
        return render_template("account.html", page=page, form=form,
                               error="Too many attempts. Please wait ten minutes and try again."), 429
    if page == "forgot":
        if not account_mail.configured():
            return mail_error()
        send_code(form.email.data, "reset")
        return redirect("/reset-password", code=303)
    response = redeem(form, page == "reset")
    if response:
        return response
    return render_template("account.html", page=page, form=form,
                           error="Check your details or request a fresh code."), 400


@accounts.before_request
def limit_form_size():
    request.max_content_length = 16384


@accounts.after_request
def private_response(response):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response


@accounts.errorhandler(psycopg2.Error)
@accounts.errorhandler(ConnectionError)
def unavailable(error):
    current_app.logger.warning("Parent account storage unavailable (%s)", type(error).__name__)
    if request.endpoint == "accounts.logout":
        # Remove local access even if the server cannot revoke the session yet.
        session.clear()
    return render_template("account.html", page="unavailable"), 503


@accounts.route("/register", defaults={"registering": True}, methods=["GET", "POST"])
@accounts.route("/login", defaults={"registering": False}, methods=["GET", "POST"])
def access(registering):
    if registering and not privacy.mode():
        return render_template("account.html", page="closed"), 403
    if session.get("parent_token"):
        return redirect(url_for("accounts.family"))
    page = "register" if registering else "login"
    form = RegistrationForm() if registering else LoginForm()
    if not form.validate_on_submit():
        return render_template("account.html", page=page, form=form), 400 if form.errors else 200
    if not allow_attempt(form.email.data):
        return render_template("account.html", page=page, form=form,
                               error="Too many attempts. Please wait ten minutes and try again."), 429
    if registering and not account_mail.configured():
        return mail_error()
    result = authenticate(form, registering)
    if not result:
        message = ("We couldn't create this account. Check your details or sign in."
                   if registering else "Check your email and password and try again.")
        return render_template("account.html", page=page, form=form, error=message), 400
    return result


class UnlockForm(FlaskForm):
    password = PasswordField("Parent password", validators=[DataRequired(), Length(max=128)])


class StudentForm(FlaskForm):
    nickname = StringField("Student nickname", filters=[clean], validators=[
        DataRequired(), Length(max=40),
        Regexp(r"^[^@\x00-\x1f\x7f]+$", message="Use a nickname, not an email address.")])
    grade_level = SelectField("Grade level", validators=[DataRequired()])


def family_required(view):
    """Load the family from the authenticated session, never from the URL."""
    @wraps(view)
    def checked(*args, **kwargs):
        token = session.get("parent_token")
        if not token:
            return redirect("/login")
        with transaction() as cur:
            lock = " FOR UPDATE OF p, f, ps" if request.method == "POST" else ""
            cur.execute("""
                SELECT f.id, f.name, p.email, ps.student_id, ps.token_hash,
                       ps.parent_until > now() AS unlocked, ps.parent_id,
                       p.consent_version, p.consent_mode, p.withdrawn_at
                FROM parent_sessions ps
                JOIN parents p ON p.id = ps.parent_id
                JOIN families f ON f.owner_id = p.id
                WHERE ps.token_hash = %s AND ps.expires_at > now() AND p.email_verified_at IS NOT NULL
            """ + lock, (token_hash(token),))
            account = cur.fetchone()
            if account:
                if not account["unlocked"] and request.endpoint != "accounts.unlock":
                    if request.method != "GET" and request.method != "HEAD":
                        abort(403)
                    return redirect("/parent/unlock")
                account["allowed"] = (account["consent_version"] == privacy.VERSION
                                      and account["consent_mode"] == privacy.mode()
                                      and account["consent_mode"] is not None)
                collecting = request.endpoint == "accounts.profile" or (
                    request.endpoint == "accounts.change_student" and
                    kwargs.get("action") in {"learn", "select", "restore"})
                if collecting and not account["allowed"]:
                    if request.method == "POST":
                        abort(403)
                    return redirect("/family/privacy", code=303)
                return view(cur, account, *args, **kwargs)
        session.clear()
        return redirect("/login")
    return checked


@accounts.route("/parent/unlock", methods=["GET", "POST"])
@family_required
def unlock(cur, account):
    form = UnlockForm()
    if not form.validate_on_submit():
        return render_template("account.html", page="unlock", form=form), 400 if form.errors else 200
    if not allow_attempt(account["email"], "unlock"):
        return render_template("account.html", page="unlock", form=form,
                               error="Please wait ten minutes and try again."), 429
    cur.execute("SELECT password_hash FROM parents WHERE id=%s", (account["parent_id"],))
    if not check_password_hash(cur.fetchone()["password_hash"], form.password.data):
        return render_template("account.html", page="unlock", form=form,
                               error="Check your password and try again."), 400
    # Rotate the session without extending the original sign-in lifetime.
    token = secrets.token_urlsafe(32)
    cur.execute("""UPDATE parent_sessions SET token_hash=%s, student_id=NULL, selection_key=NULL,
                   parent_until=now()+interval '15 minutes' WHERE token_hash=%s""",
                (token_hash(token), account["token_hash"]))
    session.clear()
    session.permanent = True
    session["parent_token"] = token
    return redirect("/family", code=303)


def owned_student(cur, account, student_id):
    cur.execute("""
        SELECT id, display_name, grade_level, archived FROM students
        WHERE family_id = %s AND id = %s AND id <> 1 AND role = 'student'
    """, (account["id"], student_id))
    student = cur.fetchone()
    if not student:
        abort(404)
    return student


@accounts.get("/family")
@family_required
def family(cur, account):
    cur.execute("""
        SELECT id, display_name, grade_level, archived FROM students
        WHERE family_id = %s AND id <> 1 AND role = 'student'
        ORDER BY archived, lower(display_name), id
    """, (account["id"],))
    return render_template("account.html", page="family", account=account, form=FlaskForm(),
                           students=cur.fetchall(), grades=current_app.config["ACADEMY_GRADES"])


@accounts.route("/family/students/new", methods=["GET", "POST"])
@accounts.route("/family/students/<int:student_id>/edit", methods=["GET", "POST"])
@family_required
def profile(cur, account, student_id=None):
    student = owned_student(cur, account, student_id) if student_id is not None else None
    form = StudentForm(nickname=student["display_name"] if student else "",
                       grade_level=student["grade_level"] if student else "")
    grades = current_app.config["ACADEMY_GRADES"]
    form.grade_level.choices = [("", "Choose a grade")] + [(k, v["name"]) for k, v in grades.items()]
    if form.validate_on_submit():
        name, grade = form.nickname.data, form.grade_level.data
        cur.execute("""
            SELECT 1 FROM students WHERE family_id = %s AND lower(display_name) = lower(%s)
                AND id <> %s
        """, (account["id"], name, student_id or 0))
        if cur.fetchone():
            form.nickname.errors.append("This nickname is already used. Check archived profiles too.")
        else:
            if student:
                cur.execute("""
                    UPDATE students SET display_name = %s, grade_level = %s
                    WHERE family_id = %s AND id = %s
                """, (name, grade, account["id"], student_id))
            else:
                cur.execute("""
                    INSERT INTO students (family_id, username, display_name, grade_level)
                    VALUES (%s, %s, %s, %s)
                """, (account["id"], "student_" + secrets.token_hex(16), name, grade))
            return redirect("/family", code=303)
    return render_template("student.html", page="profile", student=student, form=form), (
        400 if form.errors else 200)


@accounts.post("/family/students/<int:student_id>/<action>")
@family_required
def change_student(cur, account, student_id, action):
    if not FlaskForm().validate_on_submit():
        abort(400)
    student = owned_student(cur, account, student_id)
    if action in ("select", "learn") and not student["archived"]:
        # Each selection gets a fresh key, even after switching away and back.
        cur.execute("""
            UPDATE parent_sessions SET student_id = %s, selection_key = %s,
                parent_until = CASE WHEN %s THEN NULL ELSE parent_until END
            WHERE token_hash = %s
        """, (student_id, secrets.token_hex(32), action == "learn", account["token_hash"]))
        if action == "learn":
            return redirect("/dashboard?role=student", code=303)
    elif action in ("archive", "restore"):
        if action == "archive":
            cur.execute("""
                UPDATE parent_sessions SET student_id = NULL, selection_key = NULL
                WHERE parent_id = (SELECT owner_id FROM families WHERE id = %s) AND student_id = %s
            """, (account["id"], student_id))
        cur.execute("UPDATE students SET archived = %s WHERE family_id = %s AND id = %s",
                    (action == "archive", account["id"], student_id))
    else:
        abort(404)
    return redirect("/family", code=303)


@accounts.post("/family/clear")
@family_required
def clear_student(cur, account):
    if not FlaskForm().validate_on_submit():
        abort(400)
    cur.execute("UPDATE parent_sessions SET student_id = NULL, selection_key = NULL WHERE token_hash = %s",
                (account["token_hash"],))
    return redirect("/family", code=303)


@accounts.get("/family/students/<int:student_id>/scores")
@family_required
def scores(cur, account, student_id):
    student = owned_student(cur, account, student_id)
    cur.execute("""
        SELECT grade, subject, score, total, percentage, completed_at
        FROM quiz_scores WHERE student_id = %s ORDER BY completed_at DESC NULLS LAST, id DESC
    """, (student_id,))
    return render_template("student.html", page="scores", student=student,
                           attempts=cur.fetchall(), grades=current_app.config["ACADEMY_GRADES"],
                           subjects=current_app.config["ACADEMY_SUBJECTS"])


@accounts.get("/family/reports")
@accounts.get("/family/students/<int:student_id>/report")
@family_required
def reports(cur, account, student_id=None):
    # Authorize first, even on requests with invalid filters.
    student = owned_student(cur, account, student_id) if student_id is not None else None
    context = dict(account=account, student=student, grades=current_app.config["ACADEMY_GRADES"],
                   subjects=current_app.config["ACADEMY_SUBJECTS"])
    try:
        dates = report_dates(request.args)
    except ValueError as error:
        return render_template("reports.html", error=str(error), dates={}, **context), 400
    report = (student_report(cur, account["id"], student_id, dates) if student
              else family_report(cur, account["id"], dates))
    return render_template("reports.html", dates=dates, report=report, **context)


class PasswordChangeForm(FlaskForm):
    current = PasswordField("Current password", validators=[DataRequired(), Length(max=128)])
    password = PasswordField("New password", validators=[DataRequired(), Length(min=15, max=128)])
    confirm = PasswordField("Confirm new password", validators=[DataRequired(), EqualTo("password")])


class DeleteForm(UnlockForm):
    confirmation = StringField("Type DELETE to confirm", validators=[
        DataRequired(), Regexp(r"^DELETE\Z", message="Type DELETE in capital letters.")])


@accounts.route("/family/password", methods=["GET", "POST"], defaults={"operation": "password"})
@accounts.route("/family/delete", methods=["GET", "POST"], defaults={"operation": "family"})
@accounts.route("/family/students/<int:student_id>/export", methods=["GET", "POST"],
                defaults={"operation": "export"})
@accounts.route("/family/students/<int:student_id>/delete", methods=["GET", "POST"],
                defaults={"operation": "student"})
@family_required
def manage(cur, account, operation, student_id=None):
    student = owned_student(cur, account, student_id) if student_id is not None else None
    forms = {"password": PasswordChangeForm, "export": UnlockForm,
             "student": DeleteForm, "family": DeleteForm}
    form = forms[operation]()

    def show(status, error=None):
        return render_template("manage.html", operation=operation, form=form, account=account,
                               student=student, error=error), status

    if not form.validate_on_submit():
        return show(400 if form.errors else 200)
    if not allow_attempt(account["email"], "manage"):
        return show(429, "Too many attempts. Please wait ten minutes and try again.")
    cur.execute("SELECT password_hash FROM parents WHERE id=%s", (account["parent_id"],))
    current = form.current.data if operation == "password" else form.password.data
    if not check_password_hash(cur.fetchone()["password_hash"], current):
        return show(400, "Check your current password and try again.")

    if operation == "export":
        response = jsonify(family_data.student_records(cur, account["id"], student_id))
        response.headers["Content-Disposition"] = 'attachment; filename="student-records.json"'
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    if operation == "student":
        family_data.delete_students(cur, account["id"], student_id)
        return redirect("/family", code=303)
    if operation == "family":
        family_data.delete_family(cur, account)
        session.clear()
        flash("Your family account was deleted.")
        return redirect("/login", code=303)

    if form.password.data == current:
        return show(400, "Choose a different password.")
    cur.execute("""
        UPDATE parents SET password_hash=%s, consent_hash=NULL, consent_expires=NULL, pending_signup=false, verification_hash=NULL, verification_expires=NULL,
            reset_hash=NULL, reset_expires=NULL WHERE id=%s
    """, (generate_password_hash(form.password.data, method=HASH_METHOD), account["parent_id"]))
    cur.execute("DELETE FROM parent_sessions WHERE parent_id=%s", (account["parent_id"],))
    session.clear()
    flash("Your password was changed. Sign in again on each device.")
    return redirect("/login", code=303)


@accounts.post("/logout")
def logout():
    if not FlaskForm().validate_on_submit():
        return render_template("account.html", page="expired"), 400
    token = session.get("parent_token")
    if token:
        with transaction() as cur:
            cur.execute("DELETE FROM parent_sessions WHERE token_hash = %s", (token_hash(token),))
    session.clear()
    return redirect("/", code=303)


class PermissionForm(UnlockForm):
    code = PasswordField("Permission code", filters=[clean, str.lower],
                         validators=[DataRequired(), Regexp(r"^[0-9a-f]{16}$")])


@accounts.route("/family/privacy", methods=["GET", "POST"])
@family_required
def permission(cur, account):
    action = request.form.get("decision")
    form = PermissionForm() if action == "grant" else FlaskForm()
    mode = privacy.mode()

    def show(error=None, status=200):
        return render_template("permission.html", account=account, error=error,
                               form=PermissionForm(formdata=None)), status

    if request.method != "POST":
        return show()
    if not form.validate_on_submit():
        return show("Refresh and check the form, password and 16-character code.", 400)
    parent_id, email = account["parent_id"], account["email"]
    if action in ("send", "grant"):
        if not mode or account["allowed"]:
            abort(403)
        if not allow_attempt(email, "permission-" + action):
            return show("Wait ten minutes before trying again.", 429)
        purpose = f"consent:{mode}:{privacy.VERSION}:{privacy.SCOPE}"
        try:
            if action == "send":
                code = secrets.token_hex(8)
                cur.execute("""UPDATE parents SET consent_hash=%s,
                               consent_expires=now()+interval '15 minutes' WHERE id=%s""",
                            (code_digest(email, purpose, code), parent_id))
                account_mail.deliver(email, "consent", code)
                flash("Check your parent email for the notice and a code valid for 15 minutes.")
                return redirect("/family/privacy", code=303)
            cur.execute("""SELECT password_hash FROM parents WHERE id=%s AND consent_hash=%s
                           AND consent_expires > now()""",
                        (parent_id, code_digest(email, purpose, form.code.data)))
            parent = cur.fetchone()
            if not parent or not check_password_hash(parent["password_hash"], form.password.data):
                return show("Check the code and password or request a new code.", 400)
            account_mail.deliver(email, "confirmed", "")
        except (OSError, ValueError, KeyError):
            cur.execute("UPDATE parents SET consent_hash=NULL, consent_expires=NULL WHERE id=%s", (parent_id,))
            return show("Email delivery failed. Saving stays off. Request another code later.", 503)
    elif action == "stop":
        action = "withdraw" if account["consent_version"] else "decline"
    else:
        abort(400)

    grant = action == "grant"
    cur.execute("""INSERT INTO consent_events(parent_id, notice_version, scope, decision, environment)
                   VALUES (%s,%s,%s,%s,%s)""",
                (parent_id, privacy.VERSION, privacy.SCOPE, action, mode or "closed"))
    cur.execute("""UPDATE parents SET consent_hash=NULL, consent_expires=NULL,
                   consent_version=%s, consent_mode=%s,
                   withdrawn_at=CASE WHEN %s THEN NULL ELSE COALESCE(withdrawn_at, now()) END
                   WHERE id=%s""", (privacy.VERSION if grant else None, mode if grant else None,
                                    grant, parent_id))
    cur.execute("UPDATE parent_sessions SET student_id=NULL, selection_key=NULL WHERE parent_id=%s",
                (parent_id,))
    flash("Student saving is on. Select a student to begin." if grant else
          "Student saving is off on all devices. You can still export or delete records.")
    return redirect("/family", code=303)
