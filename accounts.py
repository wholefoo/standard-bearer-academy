"""Parent accounts. Public dashboard roles never grant access to family data."""
from contextlib import closing, contextmanager
from hashlib import sha256
import hmac
import secrets

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
import psycopg2
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms import EmailField, PasswordField, StringField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp

import db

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


@accounts.get("/family")
def family():
    token = session.get("parent_token")
    if token:
        with transaction() as cur:
            cur.execute("""
                SELECT f.name, p.email FROM parent_sessions s
                JOIN parents p ON p.id = s.parent_id
                JOIN families f ON f.owner_id = p.id
                WHERE s.token_hash = %s AND s.expires_at > now()
            """, (token_hash(token),))
            account = cur.fetchone()
        if account:
            return render_template("account.html", page="family", account=account, form=FlaskForm())
        session.clear()
    return redirect("/login")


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
