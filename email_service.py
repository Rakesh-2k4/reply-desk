import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()


def send_customer_email(to_email: str, business_name: str, question: str, reply_text: str) -> tuple[bool, str | None]:
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")

    if not smtp_user or not smtp_pass:
        return False, "SMTP_USER or SMTP_PASS is not configured in environment variables."

    msg = EmailMessage()
    msg["Subject"] = f"Reply from {business_name}"
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg.set_content(
        f"Hello,\n\nThank you for reaching out to {business_name}.\n\n"
        f"Your question:\n\"{question}\"\n\n"
        f"Our reply:\n{reply_text}\n\n"
        f"Best regards,\n{business_name} Team"
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True, None
    except Exception as exc:
        return False, str(exc)
