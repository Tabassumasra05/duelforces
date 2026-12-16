"""Email delivery for password reset links via SMTP, with a dev-mode console log fallback."""

import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger("duelforces.email")


def send_password_reset_email(to_email: str, reset_link: str) -> None:
    """Send a one-time password reset link by email, or log it when SMTP is not configured."""
    if not settings.smtp_host:
        logger.warning("[DEV RESET LINK] Email=%s | Link=%s", to_email, reset_link)
        print(f"[DEV RESET LINK] Email={to_email} | Link={reset_link}", flush=True)
        return

    msg = EmailMessage()
    msg["Subject"] = "DuelForces Password Reset Link"
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"Hi,\n\n"
        f"Click the one-time link below to reset your DuelForces password:\n\n"
        f"    {reset_link}\n\n"
        f"This link expires in 30 minutes.\n"
        f"If you did not request this, you can safely ignore this email.\n\n"
        f"- DuelForces"
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
