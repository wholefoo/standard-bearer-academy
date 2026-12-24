"""Release controls shared by registration, consent and progress writes."""
import os
from contextlib import closing
from urllib.parse import urlsplit
from datetime import date

from flask import current_app, g, request
from psycopg2.extensions import parse_dsn
import psycopg2

VERSION = "2026-12-24.1"
SCOPE = "family-learning"
NOTICE = (
    "Standard Bearer Academy asks your permission as a parent or guardian to save "
    "student nicknames, grades, completed lessons, quiz answers, feedback, scores and dates "
    "for your household’s learning history. Our hosting and database providers process "
    "these records for us. No advertising or optional sharing is included. "
    "Your email is used to manage this account and send notices. "
    "Use a nickname without identifying details. You may decline and practice without saving. "
    "You can review, export, delete or withdraw permission in My family at any time. "
    "Withdrawal stops saving immediately. Remaining profiles are scheduled for removal "
    "after 30 days unless you renew permission. Inactive accounts are scheduled for "
    "removal after 730 days without sign-in."
)


def loopback():
    return (request.remote_addr in {"127.0.0.1", "::1"}
            and urlsplit(request.host_url).hostname in {"localhost", "127.0.0.1", "::1"}
            and not os.getenv("REPLIT_DEPLOYMENT")
            and not any(h.lower().startswith(("forwarded", "x-forwarded-")) for h in request.headers.keys()))


def public_issues():
    env = os.environ
    issues = []
    for name in ("ACADEMY_OPERATOR", "ACADEMY_ADDRESS", "ACADEMY_PHONE", "ACADEMY_CONTACT",
                 "ACADEMY_PROVIDERS", "ACADEMY_SECURITY_OWNER", "ACADEMY_RELEASE_RECORD",
                 "ACADEMY_SMTP_HOST", "ACADEMY_MAIL_FROM"):
        if not env.get(name, "").strip():
            issues.append(name)
    if env.get("ACADEMY_APPROVED_NOTICE") != VERSION:
        issues.append("notice approval")
    if env.get("ACADEMY_CONSENT_METHOD") != "internal-email-plus":
        issues.append("consent method approval")
    try:
        reviewed = date.fromisoformat(env.get("ACADEMY_REVIEW_DATE", ""))
        if not 0 <= (date.today() - reviewed).days < 365:
            issues.append("annual review")
    except ValueError:
        issues.append("review date")
    secret = env.get("SECRET_KEY") or env.get("SESSION_SECRET") or ""
    if len(secret) < 32 or secret != current_app.secret_key:
        issues.append("stable secret")
    if current_app.debug or current_app.testing or current_app.config.get("MAIL_CAPTURE") or env.get("ACADEMY_MAIL_OUTBOX"):
        issues.append("development settings")
    if bool(env.get("ACADEMY_SMTP_USER")) != bool(env.get("ACADEMY_SMTP_PASSWORD")):
        issues.append("mail credentials")
    try:
        if not 1 <= int(env.get("ACADEMY_SMTP_PORT", "587")) <= 65535:
            issues.append("mail port")
    except ValueError:
        issues.append("mail port")
    try:
        options = parse_dsn(env.get("DATABASE_URL", ""))
        if options.get("sslmode") != "verify-full" or not options.get("host"):
            issues.append("verified database TLS")
    except psycopg2.Error:
        issues.append("database configuration")
    return issues


def database_issues():
    import db

    issues = []
    try:
        with closing(db.get_db()) as conn, conn.cursor() as cur:
            cur.execute("SELECT consent_version, withdrawn_at FROM parents LIMIT 0")
            cur.execute("SELECT decision FROM consent_events LIMIT 0")
            cur.execute("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
            row = cur.fetchone()
            if not row or not row["ssl"]:
                issues.append("database connection TLS")
            cur.execute("SELECT rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname=current_user")
            if any(cur.fetchone().values()):
                issues.append("excess database privileges")
            cur.execute("""SELECT 1 FROM privacy_maintenance WHERE
                           completed_at BETWEEN now()-interval '48 hours' AND now()""")
            if not cur.fetchone():
                issues.append("daily cleanup overdue")
    except (psycopg2.Error, ConnectionError):
        issues.append("database or schema unavailable")
    return issues


def mode():
    access = os.getenv("ACADEMY_ACCESS")
    if access == "local" and loopback():
        return "local"
    if access == "public" and request.is_secure and not public_issues():
        if "release_issues" not in g:
            g.release_issues = database_issues()
        if not g.release_issues:
            return "public"
    return None


def policy():
    return dict(operator=os.getenv("ACADEMY_OPERATOR") or "Mike Mallek, Standard Bearer Academy",
                address=os.getenv("ACADEMY_ADDRESS"), phone=os.getenv("ACADEMY_PHONE"),
                contact=os.getenv("ACADEMY_CONTACT") or "boundlessvolumes@gmail.com",
                providers=os.getenv("ACADEMY_PROVIDERS"), notice=NOTICE, version=VERSION)


def notice_text():
    info = policy()
    contact = " · ".join(item for item in (info["operator"], info["address"], info["phone"],
                                            info["contact"], info["providers"]) if item)
    return f"{NOTICE}\n\n{contact}\nPrivacy policy: https://standardbeareracademy.com/privacy\nNotice {VERSION}"
