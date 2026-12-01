import os
import json
import socket
import smtplib
import urllib.request
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465").strip())
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()


def send_customer_email(to_email: str, business_name: str, question: str, reply_text: str) -> tuple[bool, str | None]:
    subject = f"Reply from {business_name}"
    body = (
        f"Hello,\n\n"
        f"Thank you for contacting {business_name}.\n\n"
        f"Your Question:\n{question}\n\n"
        f"Our Answer:\n{reply_text}\n\n"
        f"Best regards,\n{business_name}"
    )

    if RESEND_API_KEY:
        try:
            payload = json.dumps({
                "from": f"{business_name} <onboarding@resend.dev>",
                "to": [to_email],
                "subject": subject,
                "text": body,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.resend.com/emails",
                data=payload,
                headers={
                    "Authorization": f"Bearer {RESEND_API_KEY}",
                    "Content-Type": "application/json",
                    "User-Agent": "ReplyDesk/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                if 200 <= resp.status < 300:
                    return True, None
                return False, f"Resend API status {resp.status}"
        except Exception as exc:
            return False, str(exc)

    if not SMTP_USER or not SMTP_PASS:
        return False, "SMTP credentials not configured."

    msg = MIMEMultipart()
    msg["From"] = f"{business_name} <{SMTP_USER}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        server_ip = socket.gethostbyname(SMTP_HOST)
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
