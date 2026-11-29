import os
import smtplib
from pathlib import Path
from email.message import EmailMessage
from urllib.parse import quote
from html import escape

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "false").lower() in {
    "1", "true", "yes", "on"
}

EMAIL_FROM = os.getenv("EMAIL_FROM") or SMTP_USERNAME
APP_BASE_URL = os.getenv(
    "APP_BASE_URL", "http://localhost:5173"
).rstrip("/")


def send_verification_email(email: str, token: str) -> None:
    if not SMTP_USERNAME or not SMTP_PASSWORD:
        raise RuntimeError("SMTP credentials are not configured.")

    if not EMAIL_FROM:
        raise RuntimeError("EMAIL_FROM is not configured.")

    verification_url = (
        f"{APP_BASE_URL}/verify-email?token={quote(token, safe='')}"
    )

    message = EmailMessage()
    message["Subject"] = "Verify your ASCND email"
    message["From"] = EMAIL_FROM
    message["To"] = email

    message.set_content(
        "You're one step away from starting your ascension.\n\n"
        "Confirm your email address using this link:\n"
        f"{verification_url}\n\n"
        "This verification link expires in 30 minutes.\n"
        "If you didn't create an ASCND account, ignore this email."
    )

    safe_url = escape(verification_url, quote=True)

    message.add_alternative(
        f"""\
<!DOCTYPE html>
<html>
<body style="
    margin: 0;
    padding: 40px 20px;
    background: #030712;
    color: #f8fafc;
    font-family: Arial, sans-serif;
">
    <div style="
        max-width: 520px;
        margin: 0 auto;
        padding: 40px;
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 16px;
    ">
        <h1>Verify your ASCND account</h1>

        <p style="color: #94a3b8; line-height: 1.6;">
            You're one step away from starting your ascension.
            Confirm your email address to continue.
        </p>

        <p style="margin: 32px 0;">
            <a href="{safe_url}" style="
                display: inline-block;
                padding: 14px 22px;
                background: #38bdf8;
                color: #020617;
                text-decoration: none;
                font-weight: 700;
                border-radius: 10px;
            ">Verify my email</a>
        </p>

        <p style="
            color: #64748b;
            font-size: 13px;
            line-height: 1.5;
        ">
            This verification link expires in 30 minutes.
            If you didn't create an ASCND account, you can
            safely ignore this email.
        </p>
    </div>
</body>
</html>
""",
        subtype="html",
    )

    try:
        if SMTP_USE_SSL:
            with smtplib.SMTP_SSL(
                SMTP_HOST, SMTP_PORT, timeout=20
            ) as server:
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        else:
            with smtplib.SMTP(
                SMTP_HOST, SMTP_PORT, timeout=20
            ) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)

    except (smtplib.SMTPException, OSError) as exc:
        raise RuntimeError(
            "Could not send verification email through SMTP."
        ) from exc
