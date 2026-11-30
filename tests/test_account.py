"""
Password change and recovery (dashboard/account.py) on a temporary user store — the real users.yaml is never touched.

  .venv\\Scripts\\python -m pytest tests\\test_account.py -q
"""
import sys
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "dashboard"
sys.path.insert(0, str(DASH))
import account  # noqa: E402
import auth  # noqa: E402
import notify  # noqa: E402

PW = "Strong-Pass2026"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "USERS", tmp_path / "users.yaml")
    monkeypatch.setattr(account, "STATE", tmp_path / "recovery.json")
    monkeypatch.setattr(auth, "ATTEMPTS", tmp_path / "attempts.json")
    auth.save_users({"sara": {"name": "Sara", "department": "risk", "role": "risk_analyst", "password": "",
                              "active": True, "email": "sara@example.com", "phone": "+201000000000"}})
    assert account.set_password("sara", PW) == []
    sent = []
    monkeypatch.setattr(notify, "email_ready", lambda: True)
    monkeypatch.setattr(notify, "sms_ready", lambda: True)
    monkeypatch.setattr(notify, "send_email", lambda to, subj, body: sent.append(("email", to, body)))
    monkeypatch.setattr(notify, "send_sms", lambda to, body: sent.append(("sms", to, body)))
    return sent


def code_in(msg):
    import re
    return re.search(r"\b(\d{6})\b", msg).group(1)


def test_policy():
    assert account.policy_errors("sara", "short1") == ["min_length"]
    assert "letters_digits" in account.policy_errors("sara", "onlyletters-here")
    assert "not_username" in account.policy_errors("sara", "sara12345678")
    assert account.policy_errors("sara", PW) == []


def test_password_never_stored_in_clear(store):
    raw = auth.USERS.read_text(encoding="utf-8")
    assert PW not in raw and "Strong" not in raw
    assert len(auth.load_users()["sara"]["partial"]) == account.PARTIAL_SETS


def test_change_password_signs_out_other_sessions(store):
    u = auth.login("sara", PW)
    assert account.change_password("sara", "wrong", "New-Pass-2027") == ["wrong_current"]
    assert account.change_password("sara", PW, PW) == ["same_as_old"]
    assert account.change_password("sara", PW, "New-Pass-2027") == []
    assert auth.refresh(u) is None                                    # old session is out
    assert auth.login("sara", "New-Pass-2027") and not auth.login("sara", PW)


def test_email_code_flow(store):
    assert set(account.methods("sara")) == {"email", "sms", "partial"}
    assert account.methods("sara")["email"] == "sa***@example.com"
    assert account.reset_password("sara", "Other-Pass-2027") == ["not_verified"]
    ok, _ = account.send_code("sara", "email")
    assert ok and store[-1][0] == "email"
    assert account.send_code("sara", "email") == (False, "wait")       # one code per minute
    assert not account.verify_code("sara", "000000" if code_in(store[-1][2]) != "000000" else "111111")
    assert account.verify_code("sara", code_in(store[-1][2]))
    assert account.reset_password("sara", "Other-Pass-2027") == []
    assert auth.login("sara", "Other-Pass-2027")
    assert "Other-Pass" not in account.STATE.read_text() and code_in(store[-1][2]) not in account.STATE.read_text()


def test_code_locks_after_five_wrong(store):
    account.send_code("sara", "sms")
    real = code_in(store[-1][2])
    wrong = "123456" if real != "123456" else "654321"
    for _ in range(account.CODE_TRIES):
        assert not account.verify_code("sara", wrong)
    assert account.recovery_locked("sara") and not account.verify_code("sara", real)
    assert account.methods("sara") == {}


def test_partial_password(store):
    pos = account.partial_challenge("sara")
    assert len(pos) == 4 and pos == account.partial_challenge("sara")  # same positions until answered
    assert account.verify_partial("sara", [PW[p - 1] for p in pos])
    assert account.reset_password("sara", "Third-Pass-2028") == []


def test_partial_locks_after_three_wrong(store):
    for _ in range(account.PARTIAL_TRIES):
        pos = account.partial_challenge("sara")
        assert not account.verify_partial("sara", ["#"] * len(pos))
    assert account.recovery_locked("sara") and account.partial_challenge("sara") is None


def test_unconfigured_channel_not_offered(store, monkeypatch):
    monkeypatch.setattr(notify, "email_ready", lambda: False)
    monkeypatch.setattr(notify, "sms_ready", lambda: False)
    assert set(account.methods("sara")) == {"partial"}
    assert account.send_code("sara", "email") == (False, "method_unavailable")


def test_delivery_failure_stores_no_code(store, monkeypatch):
    def boom(*a):
        raise OSError("smtp down")
    monkeypatch.setattr(notify, "send_email", boom)
    assert account.send_code("sara", "email") == (False, "delivery_failed")
    assert "code" not in account._state().get("sara", {})


# ── the app itself (AppTest), reading the real config read-only ──
def app_run(state=None):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=120)
    for k, v in (state or {}).items():
        at.session_state[k] = v
    at.run()
    return at


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_login_page_in_both_languages(lang):
    at = app_run({"lang": lang})
    assert not at.exception
    assert any(b.label in ("تسجيل الدخول", "Sign in") for b in at.button) or at.text_input


def test_issued_password_forces_change_first():
    users = auth.load_users()
    if "shady" not in users:
        pytest.skip("no shady user")
    u = auth.build_user("shady", users["shady"])
    if not u.must_change:
        pytest.skip("shady already set a password")
    at = app_run({"lang": "en", "user": u})
    assert not at.exception
    assert any("must set your own password" in w.value for w in at.warning)
    assert not any("Executive overview" in x.value for x in at.title)      # no data page before the change


# ── verifier 2026-11-29: enumeration, reset-by-new-code, send limits, lock rule ──
def test_new_code_does_not_reset_failures(store, monkeypatch):
    monkeypatch.setattr(account, "RESEND_WAIT", 0)
    for i in range(account.CODE_TRIES):
        account.send_code("sara", "email")                      # a fresh code every time ...
        real = code_in(store[-1][2])
        assert not account.verify_code("sara", "000000" if real != "000000" else "111111")
    assert account.recovery_locked("sara")                       # ... still locked after CODE_TRIES wrong codes


def test_hourly_send_limit(store, monkeypatch):
    monkeypatch.setattr(account, "RESEND_WAIT", 0)
    results = [account.send_code("sara", "sms")[1] for _ in range(account.MAX_SENDS_PER_HOUR + 2)]
    assert results[:account.MAX_SENDS_PER_HOUR] == ["sent"] * account.MAX_SENDS_PER_HOUR
    assert results[-1] == "wait"


def test_unknown_user_looks_like_a_real_one(store):
    assert set(account.public_methods()) == {"email", "sms", "partial"}       # same list for any name
    assert account.send_code("nobody", "email") == (False, "method_unavailable")  # page shows the same "sent" text
    pos = account.partial_challenge("nobody")
    assert pos and len(pos) == 4 and pos == account.partial_challenge("nobody")   # stable fake challenge
    for _ in range(account.PARTIAL_TRIES):
        account.partial_challenge("nobody")
        assert not account.verify_partial("nobody", list("abcd"))
    assert account.recovery_locked("nobody")                      # same lock behaviour as a real account


def test_login_lock_needs_five_failures_within_window(tmp_path, monkeypatch):
    import json
    import time as _t
    monkeypatch.setattr(auth, "ATTEMPTS", tmp_path / "a.json")
    now = _t.time()
    spread = [now - 29 * 60 + i * 7 * 60 for i in range(5)]       # 5 failures over 28 minutes
    (tmp_path / "a.json").write_text(json.dumps({"u": spread}))
    assert not auth.locked("u", now=now)
    burst = [now - 60 + i for i in range(5)]
    (tmp_path / "a.json").write_text(json.dumps({"u": burst}))
    assert auth.locked("u", now=now) and not auth.locked("u", now=now + 16 * 60)
