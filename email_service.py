import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")


def send_customer_email(
    to_email: str,
    business_name: str,
    customer_question: str,
    owner_reply: str,
) -> tuple[bool, str | None]:
    if not SMTP_USER or not SMTP_PASS:
        return False, "SMTP_USER or SMTP_PASS is not configured."

    msg = EmailMessage()
    msg["Subject"] = f"Reply from {business_name}"
    msg["From"] = f"{business_name} <{SMTP_USER}>"
    msg["To"] = to_email
    msg.set_content(
        f"Hi,\n\n"
        f"You recently asked {business_name}:\n"
        f"\"{customer_question}\"\n\n"
        f"Here is our reply:\n"
        f"{owner_reply}\n\n"
        f"Best regards,\n"
        f"{business_name}"
    )

    try:
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as server:
                server.login(SMTP_USER, SMTP_PASS)
                server.send_message(msg)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
                server.send_message(msg)
        return True, None
    except Exception as exc:
        return False, str(exc)
