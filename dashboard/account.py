"""
Password change and password recovery for the dashboard.

Recovery factors:
  email  : a 6-digit one-time code sent to the registered e-mail (needs SMTP settings, see notify.py)
  sms    : the same code sent to the registered phone (needs Twilio settings, see notify.py)
  partial: type 4 characters of the current password at 4 random positions ("partial password").
           The password itself is never stored: when a password is set we store a slow salted hash of the 4 characters
           for each of PARTIAL_SETS random position-sets; the challenge asks one of them. Weaker than a code (it reveals
           whether 4 characters are right), so it allows PARTIAL_TRIES attempts and then locks recovery for LOCK_MIN.
One-time codes are hashed at rest and valid CODE_TTL. Failures are counted PER USER, not per code, so asking for a new
code never resets them (verifier 2026-11-29): CODE_TRIES wrong codes or PARTIAL_TRIES wrong characters lock recovery
for LOCK_MIN. Sending is limited to one code per RESEND_WAIT and MAX_SENDS_PER_HOUR per user (SMS cost / spam).
No user enumeration: the page offers the configured channels for ANY username and never shows the destination; an
unknown user gets the same answers, the same limits and a stable fake partial-password challenge.
State: config/recovery.json (git-ignored). Password policy: >= 10 characters with letters and digits, not the username.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time

from auth import CONFIG, hash_password, load_users, save_users, verify_password

STATE = CONFIG / "recovery.json"
CODE_TTL, CODE_TRIES, RESEND_WAIT, MAX_SENDS_PER_HOUR = 10 * 60, 5, 60, 5
PARTIAL_SETS, PARTIAL_LEN, PARTIAL_TRIES, PARTIAL_ROUNDS = 12, 4, 3, 120_000
LOCK_MIN = 30


# ── policy ──
def policy_errors(username: str, password: str) -> list[str]:
    e = []
    if len(password) < 10:
        e.append("min_length")
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        e.append("letters_digits")
    if username.lower() in password.lower():
        e.append("not_username")
    return e


def _partial_hash(chars: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", chars.encode(), salt, PARTIAL_ROUNDS).hex()


def _partial_sets(password: str) -> list[dict]:
    if len(password) < PARTIAL_LEN:
        return []
    out = []
    for _ in range(PARTIAL_SETS):
        pos = sorted(secrets.SystemRandom().sample(range(len(password)), PARTIAL_LEN))
        salt = os.urandom(16)
        out.append({"pos": pos, "salt": salt.hex(), "hash": _partial_hash("".join(password[i] for i in pos), salt)})
    return out


def set_password(username: str, new_password: str, must_change: bool = False) -> list[str]:
    """Store a new password (+ partial-password sets) and sign out every other session. Returns policy errors."""
    errs = policy_errors(username, new_password)
    if errs:
        return errs
    users = load_users()
    u = users[username]
    u["password"] = hash_password(new_password)
    u["partial"] = _partial_sets(new_password)
    u["pw_version"] = int(u.get("pw_version", 0)) + 1
    u["must_change"] = must_change
    u["password_changed_at"] = int(time.time())
    save_users(users)
    _clear(username)
    return []


def change_password(username: str, current: str, new_password: str) -> list[str]:
    u = load_users().get(username)
    if not u or not verify_password(current, u.get("password", "")):
        return ["wrong_current"]
    if current == new_password:
        return ["same_as_old"]
    return set_password(username, new_password)


# ── recovery state ──
def _state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st: dict) -> None:
    STATE.write_text(json.dumps(st), encoding="utf-8")


def _clear(username: str) -> None:
    st = _state()
    if st.pop(username, None) is not None:
        _save(st)


def _server_key(st: dict) -> bytes:
    if "_k" not in st:
        st["_k"] = os.urandom(32).hex()
    return bytes.fromhex(st["_k"])


def recovery_locked(username: str) -> bool:
    return _state().get(username, {}).get("locked_until", 0) > time.time()


def _lock(rec: dict) -> None:
    rec["locked_until"] = time.time() + LOCK_MIN * 60
    rec.pop("code", None)
    rec.pop("challenge", None)
    rec["code_fails"] = rec["partial_fails"] = 0


def mask_contact(value: str) -> str:
    if not value:
        return ""
    if "@" in value:
        name, dom = value.split("@", 1)
        return name[:2] + "***@" + dom
    return value[:4] + "*" * max(len(value) - 6, 2) + value[-2:]


def public_methods() -> list[str]:
    """What the recovery page offers for ANY username: configured channels + partial password. Reveals nothing."""
    import notify
    return [m for m, ok in (("email", notify.email_ready()), ("sms", notify.sms_ready()), ("partial", True)) if ok]


def methods(username: str) -> dict:
    """Methods that really work for this account now: {method: masked destination or ''} (admin page / tests only)."""
    import notify
    u = load_users().get(username)
    if not u or not u.get("active", True) or recovery_locked(username):
        return {}
    m = {}
    if u.get("email") and notify.email_ready():
        m["email"] = mask_contact(u["email"])
    if u.get("phone") and notify.sms_ready():
        m["sms"] = mask_contact(u["phone"])
    if u.get("partial"):
        m["partial"] = ""
    return m


def _code_hash(username: str, code: str, salt: str) -> str:
    return hmac.new(bytes.fromhex(salt), f"{username}:{code}".encode(), "sha256").hexdigest()


def send_code(username: str, method: str, lang: str = "en") -> tuple[bool, str]:
    """Create a one-time code and deliver it. Returns (ok, reason). The page shows the same text for 'sent' and
    'method_unavailable' (unknown user, no e-mail / phone), so nobody learns whether an account exists."""
    import notify
    st = _state()
    rec = st.setdefault(username, {})
    now = time.time()
    sends = [x for x in rec.get("sends", []) if now - x < 3600]
    if (sends and now - sends[-1] < RESEND_WAIT) or len(sends) >= MAX_SENDS_PER_HOUR:
        return False, "wait"
    rec["sends"] = sends + [now]                       # counted for unknown users too: same limits, same answers
    _save(st)
    if method == "partial" or method not in methods(username):
        return False, "method_unavailable"
    code = f"{secrets.randbelow(10**6):06d}"
    salt = os.urandom(16).hex()
    u = load_users()[username]
    text = {"en": f"FinTech Customer 360: your password reset code is {code}. It expires in 10 minutes. "
                  "If you did not ask for it, ignore this message.",
            "ar": f"FinTech Customer 360: كود إعادة تعيين كلمة السر هو {code}، صالح لمدة 10 دقائق. "
                  "لو مش انت اللي طلبته تجاهل الرسالة."}[lang]
    try:
        if method == "email":
            notify.send_email(u["email"], "Password reset code / كود إعادة كلمة السر", text)
        else:
            notify.send_sms(u["phone"], text)
    except Exception:                                   # delivery failed: no code is stored
        return False, "delivery_failed"
    st = _state()
    st.setdefault(username, {})["code"] = {"hash": _code_hash(username, code, salt), "salt": salt,
                                           "exp": time.time() + CODE_TTL}
    _save(st)
    return True, "sent"


def verify_code(username: str, code: str) -> bool:
    if recovery_locked(username):
        return False
    st = _state()
    rec = st.setdefault(username, {})
    c = rec.get("code")
    ok = bool(c) and time.time() <= c["exp"] and hmac.compare_digest(c["hash"], _code_hash(username, code.strip(), c["salt"]))
    if ok:
        rec["verified_until"] = time.time() + CODE_TTL
        rec.pop("code", None)
        rec["code_fails"] = 0
    else:
        rec["code_fails"] = rec.get("code_fails", 0) + 1      # per user: a new code does not reset it
        if rec["code_fails"] >= CODE_TRIES:
            _lock(rec)
    _save(st)
    return ok


def partial_challenge(username: str) -> list[int] | None:
    """1-based positions to ask for, kept until answered (reloading cannot pick an easier set). Unknown users and
    accounts without partial sets get a stable fake challenge, so the page looks the same for every name."""
    if recovery_locked(username):
        return None
    st = _state()
    key = _server_key(st)
    rec = st.setdefault(username, {})
    u = load_users().get(username)
    sets = (u or {}).get("partial") or []
    if "challenge" not in rec:
        rec["challenge"] = secrets.randbelow(len(sets)) if sets else -1
    _save(st)
    if rec["challenge"] >= 0 and sets:
        return [p + 1 for p in sets[rec["challenge"]]["pos"]]
    digest = hmac.new(key, username.encode(), "sha256").digest()
    pos = []
    for b in digest:                                    # 4 distinct positions in 1..10, stable per username
        p = b % 10 + 1
        if p not in pos:
            pos.append(p)
        if len(pos) == PARTIAL_LEN:
            break
    return sorted(pos)


def verify_partial(username: str, chars: list[str]) -> bool:
    if recovery_locked(username):
        return False
    st = _state()
    rec = st.setdefault(username, {})
    if "challenge" not in rec or len(chars) != PARTIAL_LEN or any(len(c) != 1 for c in chars):
        return False
    u = load_users().get(username)
    ok = False
    if u and u.get("active", True) and u.get("partial") and rec["challenge"] >= 0:
        s = u["partial"][rec["challenge"]]
        ok = hmac.compare_digest(s["hash"], _partial_hash("".join(chars), bytes.fromhex(s["salt"])))
    else:
        _partial_hash("".join(chars), b"0" * 16)        # same cost for unknown users
    rec.pop("challenge", None)                          # next try asks other positions
    if ok:
        rec["verified_until"] = time.time() + CODE_TTL
        rec["partial_fails"] = 0
    else:
        rec["partial_fails"] = rec.get("partial_fails", 0) + 1
        if rec["partial_fails"] >= PARTIAL_TRIES:
            _lock(rec)
    _save(st)
    return ok


def reset_password(username: str, new_password: str) -> list[str]:
    """Only after a verified factor (code or partial password) in the last 10 minutes."""
    if _state().get(username, {}).get("verified_until", 0) < time.time():
        return ["not_verified"]
    return set_password(username, new_password)
