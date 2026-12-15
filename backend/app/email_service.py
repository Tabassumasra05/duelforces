"""Email delivery for OTPs via SMTP, with a dev-mode console log fallback."""

import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger("duelforces.email")


def send_otp_email(to_email: str, code: str, purpose: str) -> None:
    """Send a 6-digit OTP email, or print it to backend logs if SMTP is not configured."""
    action_label = "verify your DuelForces account" if purpose == "register" else "reset your DuelForces password"

    if not settings.smtp_host:
        # In local development without SMTP, logging the OTP lets us test the full flow easily.
        logger.warning("[DEV OTP] Email=%s | Purpose=%s | Code=%s", to_email, purpose, code)
        print(f"[DEV OTP] Email={to_email} | Purpose={purpose} | Code={code}", flush=True)
        return

    msg = EmailMessage()
    msg["Subject"] = "DuelForces Verification Code" if purpose == "register" else "DuelForces Password Reset Code"
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"Hi,\n\n"
        f"Use the 6-digit code below to {action_label}:\n\n"
        f"    {code}\n\n"
        f"This code expires in 10 minutes.\n"
        f"If you did not request this, you can safely ignore this email.\n\n"
        f"- DuelForces (IIIT Allahabad)"
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
