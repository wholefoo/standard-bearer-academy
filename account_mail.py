"""Transactional account email. Local delivery requires explicit loopback opt-in."""
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
import logging
import os
from pathlib import Path
import secrets
import smtplib
import ssl

from flask import current_app

import privacy


_mailer = ThreadPoolExecutor(max_workers=2)


def local_outbox():
    if privacy.mode() == "local":
        return os.getenv("ACADEMY_MAIL_OUTBOX")


def configured():
    return bool(current_app.config.get("MAIL_CAPTURE") or local_outbox() or
                (os.getenv("ACADEMY_SMTP_HOST") and os.getenv("ACADEMY_MAIL_FROM")))


def deliver(email, purpose, code):
    capture = current_app.config.get("MAIL_CAPTURE")
    if capture:
        capture(email, purpose, code)
        return
    message = EmailMessage()
    message["From"] = os.getenv("ACADEMY_MAIL_FROM") or "academy@localhost"
    message["To"] = email
    if purpose in ("consent", "confirmed"):
        message["Subject"] = "Standard Bearer Academy – student privacy"
        body = (f"If you agree, enter {code} on the family privacy page within 15 minutes. "
                "Ignore this message to decline." if purpose == "consent" else
                "You allowed saving student records. To revoke permission, sign in and open "
                "My family → Student privacy → Withdraw permission. Contact us if this was unexpected.")
        message.set_content(privacy.notice_text() + "\n\n" + body)
    else:
        action = "verify your parent email" if purpose == "verify" else "reset your password"
        message["Subject"] = "Standard Bearer Academy – " + action
        message.set_content(
            f"Enter this code to {action} at Standard Bearer Academy:\n\n{code}\n\n"
            "It expires in 15 minutes. Never share it. If you did not request this, ignore this email.")
    outbox = local_outbox()
    if outbox:
        folder = Path(outbox)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / (purpose + "-" + secrets.token_hex(12) + ".txt")
        with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as output:
            output.write(f"To: {email}\n{message.get_content()}")
        return
    # Keep SMTP latency out of the public recovery response.
    if purpose == "reset":
        _mailer.submit(send_reset_message, message)
    else:
        send_smtp(message)


def send_reset_message(message):
    try:
        send_smtp(message)
    except (KeyError, ValueError, OSError) as error:
        logging.getLogger(__name__).warning("Reset mail failed (%s)", type(error).__name__)


def send_smtp(message):
    context = ssl.create_default_context()
    port = int(os.getenv("ACADEMY_SMTP_PORT", "587"))
    with smtplib.SMTP(os.environ["ACADEMY_SMTP_HOST"], port, timeout=10) as smtp:
        smtp.starttls(context=context)
        if os.getenv("ACADEMY_SMTP_USER"):
            smtp.login(os.environ["ACADEMY_SMTP_USER"], os.environ["ACADEMY_SMTP_PASSWORD"])
        smtp.send_message(message)
