"""Users, passwords and roles for the dashboard. Passwords are PBKDF2-SHA256 (200k rounds, per-user salt)."""
import hashlib
import hmac
import json
import os
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent / "config"
ACCESS = CONFIG / "access.yaml"
USERS = CONFIG / "users.yaml"
ROUNDS = 200_000
PAGES = ["executive", "customer360", "lending", "collections", "risk", "retail", "data_quality", "admin", "operations",
         "snowflake", "portfolio", "layers"]
PII_LEVELS = ["full", "masked", "none"]
ATTEMPTS = CONFIG / "login_attempts.json"      # failed logins per username (git-ignored)
MAX_FAILS, WINDOW, LOCK = 5, 15 * 60, 15 * 60  # 5 wrong passwords in 15 min -> locked 15 min (audit 2026-11-29 #11)


def load_access() -> dict:
    a = yaml.safe_load(ACCESS.read_text(encoding="utf-8"))
    import ops
    for name, r in a["roles"].items():               # a typo in the config must stop the app, not open data
        bad = [p for p in r["pages"] if p not in PAGES] + [j for j in r.get("jobs", []) if j not in ops.JOBS]
        if bad or r["pii"] not in PII_LEVELS:
            raise ValueError(f"role {name}: unknown pages / jobs {bad} or pii {r['pii']!r}")
        if [x for x in r.get("layers", []) if x not in ("bronze", "silver", "gold")]:
            raise ValueError(f"role {name}: unknown layers")
        if r.get("jobs") and "operations" not in r["pages"]:
            raise ValueError(f"role {name}: jobs need the operations page")
    return a


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
    return f"pbkdf2_sha256${ROUNDS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


def load_users() -> dict:
    if not USERS.exists():
        return {}
    return (yaml.safe_load(USERS.read_text(encoding="utf-8")) or {}).get("users", {})


def save_users(users: dict) -> None:
    USERS.write_text(yaml.safe_dump({"users": users}, allow_unicode=True, sort_keys=True), encoding="utf-8")


@dataclass(frozen=True)
class User:
    username: str
    name: str
    department: str
    department_name: str
    role: str
    role_label: str
    pages: tuple
    segments: tuple
    cities: tuple
    pii: str
    export: bool
    admin: bool
    pw_version: int = 0          # bumped on every password change -> other open sessions are signed out
    must_change: bool = False    # first login with an issued password -> the user must set their own
    execute: bool = False        # role may CHANGE things: edit users, run the pipeline (read + execute, 2026-11-30)
    theme: str = "light"         # the user's display mode: light / dark
    jobs: tuple = ()             # operations jobs this role may run (2026-12-09); an execute role runs every job
    layers: tuple = ()           # warehouse layers readable on the "layers" page (bronze / silver / gold)

    def can(self, page: str) -> bool:
        return page in self.pages

    def can_run(self, job: str) -> bool:
        return job in self.jobs


_DUMMY = None  # set below (needs hash_password)


def clean_username(username: str) -> str:
    """Drop invisible marks a non-English keyboard slips in (e.g. Arabic tanween typed before "shady", 2026-12-04)."""
    s = unicodedata.normalize("NFKC", username or "")
    return "".join(c for c in s if unicodedata.category(c) not in ("Mn", "Me", "Cf", "Cc")).strip().lower()


def _attempts() -> dict:
    try:
        return json.loads(ATTEMPTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def locked(username: str, now: float | None = None) -> bool:
    """Locked for LOCK seconds after the failure that made MAX_FAILS failures within WINDOW (verifier: the old rule
    also locked on 5 failures spread over 30 minutes)."""
    now = now or time.time()
    fails = sorted(t for t in _attempts().get(clean_username(username), []) if now - t < WINDOW + LOCK)
    for i in range(MAX_FAILS - 1, len(fails)):
        if fails[i] - fails[i - MAX_FAILS + 1] < WINDOW and now - fails[i] < LOCK:
            return True
    return False


def _record_fail(username: str) -> None:
    a = _attempts()
    now = time.time()
    a = {k: [t for t in v if now - t < WINDOW + LOCK] for k, v in a.items()}     # prune old entries / names
    a = {k: v for k, v in a.items() if v}
    if username in a or len(a) < 5000:                  # bounded: random names cannot grow the file forever
        a[username] = a.get(username, [])[-20:] + [now]
    ATTEMPTS.write_text(json.dumps(a), encoding="utf-8")


def login(username: str, password: str) -> User | None:
    """None for a wrong / disabled / locked account (the caller shows one message for all, so it reveals nothing)."""
    name = clean_username(username)
    if locked(name):
        return None
    u = load_users().get(name)
    # an unknown name still pays one PBKDF2 round trip, so timing does not reveal which usernames exist
    ok = verify_password(password, u.get("password", "") if u else _DUMMY)
    if not u or not u.get("active", True) or not ok:
        _record_fail(name)
        return None
    a = _attempts()
    if a.pop(name, None) is not None:
        ATTEMPTS.write_text(json.dumps(a), encoding="utf-8")
    return build_user(name, u)


def refresh(user: "User") -> "User | None":
    """Re-read the account on every page view (audit #11): a disabled user is signed out, a role change applies at once,
    and a password changed elsewhere (reset / change) signs this session out."""
    u = load_users().get(user.username)
    if not u or not u.get("active", True) or int(u.get("pw_version", 0)) != user.pw_version:
        return None
    return build_user(user.username, u)


def build_user(username: str, u: dict) -> User:
    a = load_access()
    r = a["roles"][u["role"]]
    dept = a["departments"].get(u["department"], {"name": u["department"]})
    execute = bool(r.get("execute", False))
    import ops                                   # the job keys live with the jobs (ops imports nothing from here)
    jobs = tuple(ops.JOBS) if execute else tuple(r.get("jobs", []))
    return User(username, u["name"], u["department"], dept["name"], u["role"], r["label"], tuple(r["pages"]),
                tuple(r["segments"]), tuple(r["cities"]), r["pii"], bool(r["export"]), bool(r["admin"]),
                int(u.get("pw_version", 0)), bool(u.get("must_change", False)), execute,
                "dark" if u.get("theme") == "dark" else "light", jobs,
                tuple(r.get("layers", ["bronze", "silver", "gold"] if "layers" in r["pages"] else [])))


def set_theme(username: str, mode: str) -> None:
    users = load_users()
    if username in users and mode in ("light", "dark"):
        users[username]["theme"] = mode
        save_users(users)


_DUMMY = hash_password(os.urandom(16).hex())
