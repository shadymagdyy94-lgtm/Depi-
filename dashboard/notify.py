"""
Delivery of one-time codes. Settings come from the environment / dashboard/.env (git-ignored), never from code:

  E-mail (Gmail): SMTP_HOST=smtp.gmail.com  SMTP_PORT=587  SMTP_USER=<gmail address>
                  SMTP_PASSWORD=<16-character Google App Password>  SMTP_FROM=<same address, optional>
  SMS (Twilio):   TWILIO_ACCOUNT_SID=...  TWILIO_AUTH_TOKEN=...  TWILIO_FROM=+1xxxxxxxxxx

A channel that is not configured is simply not offered on the recovery page (no fake delivery).
"""
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass


def email_ready() -> bool:
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def sms_ready() -> bool:
    return all(os.getenv(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))


def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = os.getenv("SMTP_FROM") or os.environ["SMTP_USER"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=20) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)


def send_sms(to: str, body: str) -> None:
    import base64
    import urllib.parse
    import urllib.request
    sid = os.environ["TWILIO_ACCOUNT_SID"]
    req = urllib.request.Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        data=urllib.parse.urlencode({"To": to, "From": os.environ["TWILIO_FROM"], "Body": body}).encode(),
        headers={"Authorization": "Basic " + base64.b64encode(f"{sid}:{os.environ['TWILIO_AUTH_TOKEN']}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=20) as r:
        if r.status >= 300:
            raise RuntimeError(f"Twilio HTTP {r.status}")
