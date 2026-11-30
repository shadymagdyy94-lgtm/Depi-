"""
Configure Gmail delivery of one-time codes (the only recovery channel; SMS is not used).

    python dashboard/set_gmail.py                 # asks for the 16-character App Password (hidden), saves dashboard/.env
    python dashboard/set_gmail.py --test          # sends a test e-mail to SMTP_USER with the saved settings

The password is typed into this prompt only - never into chat, code or the command line.
"""
import getpass
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

ENV = Path(__file__).resolve().parent / ".env"


def gmail_address() -> str:
    """The Gmail account that sends the codes: --email <address>, else the e-mail of the first admin user in
    config/users.yaml (git-ignored), else asked here. Never written in code (the repository is public)."""
    if "--email" in sys.argv:
        return sys.argv[sys.argv.index("--email") + 1]
    try:
        import yaml
        users = (yaml.safe_load((ENV.parent / "config" / "users.yaml").read_text(encoding="utf-8")) or {}).get("users", {})
        for u in users.values():
            if u.get("role") == "admin" and u.get("email"):
                return u["email"]
    except OSError:
        pass
    return input("Gmail address that sends the codes: ").strip()


def read_env() -> dict:
    out = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def write_env(values: dict) -> None:
    lines = ["# Gmail SMTP for one-time codes (git-ignored). SMS is not used."]
    lines += [f"{k}={v}" for k, v in values.items()]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")


def send_test(values: dict) -> None:
    msg = EmailMessage()
    msg["Subject"] = "DEPI dashboard - test e-mail"
    msg["From"] = values.get("SMTP_FROM") or values["SMTP_USER"]
    msg["To"] = values["SMTP_USER"]
    msg.set_content("Gmail delivery of recovery codes works.")
    with smtplib.SMTP(values["SMTP_HOST"], int(values.get("SMTP_PORT", "587")), timeout=20) as s:
        s.starttls()
        s.login(values["SMTP_USER"], values["SMTP_PASSWORD"])
        s.send_message(msg)


def main() -> int:
    if "--test" in sys.argv:
        values = read_env()
        if not values.get("SMTP_PASSWORD"):
            print("No password saved yet. Run: python dashboard/set_gmail.py")
            return 1
        send_test(values)
        print(f"Test e-mail sent to {values['SMTP_USER']}.")
        return 0

    pw = getpass.getpass("Google App Password (16 letters, spaces allowed, hidden): ").replace(" ", "")
    if len(pw) != 16 or not pw.isalpha():
        print("An App Password is exactly 16 letters. Nothing saved.")
        return 1
    gmail = gmail_address()
    values = {"SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": "587", "SMTP_USER": gmail,
              "SMTP_PASSWORD": pw, "SMTP_FROM": gmail}
    try:
        send_test(values)
    except smtplib.SMTPAuthenticationError:
        print("Gmail refused the login (wrong App Password or 2-Step Verification off). Nothing saved.")
        return 1
    write_env(values)
    print(f"Saved to {ENV} and a test e-mail was sent to {gmail}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
