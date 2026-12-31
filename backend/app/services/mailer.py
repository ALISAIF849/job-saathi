"""Sends email over SMTP. Works with any provider: Gmail app passwords, Brevo, SendGrid, Mailgun, SES.

Email features switch on only when SMTP_HOST, SMTP_USER and SMTP_PASSWORD are all set.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app import config

logger = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASSWORD)


def send(to: str, subject: str, body: str) -> bool:
    """Send a plain-text email. Returns False (and logs why) if it could not be sent."""
    if not enabled():
        return False
    message = EmailMessage()
    message["From"] = config.SMTP_FROM or config.SMTP_USER
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        context = ssl.create_default_context()
        if config.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=20, context=context)
        else:
            server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20)
            server.starttls(context=context)
        with server:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(message)
        return True
    except Exception as error:
        logger.error("Could not send email (%s): %s", type(error).__name__, str(error)[:200].replace(to, "<recipient>"))
        return False


def send_code(to: str, name: str, code: str, purpose: str) -> bool:
    if purpose == "verify":
        subject = f"{code} is your Job Saathi verification code"
        action = "confirm your email address"
    else:
        subject = f"{code} is your Job Saathi password reset code"
        action = "reset your password"
    body = (f"Hi {name},\n\nUse this code to {action}:\n\n    {code}\n\n"
            f"It expires in {config.EMAIL_CODE_MINUTES} minutes. If you did not ask for it, ignore this email.\n\n"
            "Job Saathi")
    return send(to, subject, body)
