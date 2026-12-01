import os
import socket
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465").strip())
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()


def _resolve_ipv4(host: str) -> str:
    try:
        return socket.gethostbyname(host)
    except Exception:
        return host


def send_customer_email(to_email: str, business_name: str, question: str, reply_text: str) -> tuple[bool, str | None]:
    if not SMTP_USER or not SMTP_PASS:
        return False, "SMTP credentials not configured (SMTP_USER / SMTP_PASS missing)."

    msg = MIMEMultipart()
    msg["From"] = f"{business_name} <{SMTP_USER}>"
    msg["To"] = to_email
    msg["Subject"] = f"Reply from {business_name}"

    body = (
        f"Hello,\n\n"
        f"Thank you for contacting {business_name}.\n\n"
        f"Your Question:\n{question}\n\n"
        f"Our Answer:\n{reply_text}\n\n"
        f"Best regards,\n{business_name}"
    )
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        server_ip = _resolve_ipv4(SMTP_HOST)
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(server_ip, 465, timeout=15) as server:
                server.login(SMTP_USER, SMTP_PASS)
                server.sendmail(SMTP_USER, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(server_ip, SMTP_PORT, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(SMTP_USER, SMTP_PASS)
                server.sendmail(SMTP_USER, [to_email], msg.as_string())
        return True, None
    except Exception as exc:
        return False, str(exc)
