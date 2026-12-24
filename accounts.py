"""Parent accounts. Public dashboard roles never grant access to family data."""
from contextlib import closing, contextmanager
from functools import wraps
from hashlib import sha256
import hmac
import secrets

from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
import psycopg2
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms import EmailField, PasswordField, SelectField, StringField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp

import db
from reports import family_report, report_dates, student_report

accounts = Blueprint("accounts", __name__)
HASH_METHOD = "pbkdf2:sha256:1000000"
# Unknown emails go through the same password check as existing accounts.
DUMMY_HASH = generate_password_hash(secrets.token_hex(), method=HASH_METHOD)


def clean(value):
    return (value or "").strip()


class LoginForm(FlaskForm):
    email = EmailField("Parent email", filters=[clean, str.lower], validators=[
        DataRequired(), Length(max=254), Email(allow_smtputf8=False)])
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


def allow_attempt(email):
    """Bound password work across workers without keeping raw addresses in counters."""
    with transaction() as cur:
        cur.execute("DELETE FROM auth_limits WHERE expires_at <= now()")
        for key, limit in (("ip:" + (request.remote_addr or ""), 100), ("email:" + email, 10)):
            bucket = hmac.digest(current_app.secret_key.encode(), key.encode(), "sha256").hex()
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


def authenticate(form, registering):
    """Create the family and its first session atomically, or verify a returning parent."""
    email = form.email.data
    password = form.password.data
    if registering:
        password_hash = generate_password_hash(password, method=HASH_METHOD)
    else:
        with transaction() as cur:
            cur.execute("SELECT id, password_hash FROM parents WHERE email = %s", (email,))
            parent = cur.fetchone()
        valid = check_password_hash(parent["password_hash"] if parent else DUMMY_HASH, password)
        if not parent or not valid:
            return None

    token = secrets.token_urlsafe(32)
    with transaction() as cur:
        if registering:
            cur.execute("""
                INSERT INTO parents (email, password_hash) VALUES (%s, %s)
                ON CONFLICT (email) DO NOTHING RETURNING id
            """, (email, password_hash))
            parent = cur.fetchone()
            if not parent:
                return None
            cur.execute("INSERT INTO families (owner_id, name) VALUES (%s, %s)",
                        (parent["id"], form.family.data))
        cur.execute("DELETE FROM parent_sessions WHERE expires_at <= now()")
        cur.execute("""
            INSERT INTO parent_sessions (token_hash, parent_id, expires_at)
            VALUES (%s, %s, now() + %s)
        """, (token_hash(token), parent["id"], current_app.permanent_session_lifetime))
    return token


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
    if session.get("parent_token"):
        return redirect(url_for("accounts.family"))
    page = "register" if registering else "login"
    form = RegistrationForm() if registering else LoginForm()
    if not form.validate_on_submit():
        return render_template("account.html", page=page, form=form), 400 if form.errors else 200
    if not allow_attempt(form.email.data):
        return render_template("account.html", page=page, form=form,
                               error="Too many attempts. Please wait ten minutes and try again."), 429
    token = authenticate(form, registering)
    if not token:
        message = ("We couldn't create this account. Check your details or sign in."
                   if registering else "Check your email and password and try again.")
        return render_template("account.html", page=page, form=form, error=message), 400
    session.clear()
    session.permanent = True
    session["parent_token"] = token
    return redirect(url_for("accounts.family"), code=303)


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
            lock = " FOR UPDATE OF f" if request.method == "POST" else ""
            cur.execute("""
                SELECT f.id, f.name, p.email, ps.student_id, ps.token_hash
                FROM parent_sessions ps
                JOIN parents p ON p.id = ps.parent_id
                JOIN families f ON f.owner_id = p.id
                WHERE ps.token_hash = %s AND ps.expires_at > now()
            """ + lock, (token_hash(token),))
            account = cur.fetchone()
            if account:
                return view(cur, account, *args, **kwargs)
        session.clear()
        return redirect("/login")
    return checked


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
    if action == "select" and not student["archived"]:
        # Each selection gets a fresh key, even after switching away and back.
        cur.execute("""
            UPDATE parent_sessions SET student_id = %s, selection_key = %s
            WHERE token_hash = %s
        """, (student_id, secrets.token_hex(32), account["token_hash"]))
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
