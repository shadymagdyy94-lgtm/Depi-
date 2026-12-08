"""
FinTech Customer 360 — departmental dashboard (Streamlit, local prototype of the Power BI layer). Arabic / English.

  .venv\\Scripts\\python dashboard\\manage_users.py init        # once: demo users, passwords in config/initial_credentials.txt
  dashboard\\RUN_DASHBOARD.bat                                 # http://localhost:8501

Login → the role (config/access.yaml) decides the pages, the customer segments / governorates (filtered in SQL)
and whether names are shown, masked or hidden. Accounts: change password, forced change of an issued password,
password recovery (code by e-mail / SMS, or characters of the password) — see account.py.
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account  # noqa: E402
from auth import clean_username, login, refresh  # noqa: E402
from i18n import t  # noqa: E402
from theme import apply_mode, inject_css  # noqa: E402
from views import PAGES  # noqa: E402

st.set_page_config(page_title="FinTech Customer 360", page_icon="🏦", layout="wide")
st.session_state.setdefault("lang", "ar")
# Light / dark: Streamlit's own theme switch (menu ⋮ -> Settings -> Light / Dark / System; remembered by the browser).
# Both palettes are in .streamlit/config.toml ([theme.light] / [theme.dark]); the page CSS and the charts follow the
# active one. (Switching the theme from Python each run made the browser re-render in a loop - 2026-11-30.)
st.session_state["mode"] = "dark" if st.context.theme.type == "dark" else "light"


def snowflake_status() -> str:
    """Sidebar line: when the data was last checked against / updated from Snowflake (bronze/snowflake_autosync.py)."""
    from datetime import datetime
    from data import ROOT
    audit = ROOT / "lake" / "_audit"
    chk, upd = audit / "snowflake_last_check.txt", audit / "snowflake_signature.json"
    hm = lambda p: datetime.fromtimestamp(p.stat().st_mtime).strftime("%H:%M") if p.exists() else "—"  # noqa: E731
    return f"❄️ Snowflake · {t('checked')} {hm(chk)} · {t('data updated')} {hm(upd)}"


with st.sidebar:
    st.session_state["lang"] = "ar" if st.radio(t("Language"), ["العربية", "English"], horizontal=True,
                                               index=0 if st.session_state["lang"] == "ar" else 1) == "العربية" else "en"
    st.caption("🌙 " + t("Dark mode: menu ⋮ (top corner) → Dark"))
apply_mode(st.session_state["mode"])
inject_css(st.session_state["lang"] == "ar", st.session_state["mode"])


def sign_out():
    lang = st.session_state.get("lang", "ar")
    st.session_state.clear()
    st.session_state["lang"] = lang


def policy_hint():
    st.caption(t("Password rules: at least 10 characters, letters and digits, not your username."))


def show_errors(errs):
    st.error(" · ".join(t(e) for e in errs))


# ─────────────────────────── signed out ───────────────────────────
def login_page():
    st.title("🏦 FinTech Customer 360")
    st.caption(t("Sign in with your dashboard account"))
    with st.form("login"):
        u = st.text_input(t("Username"))
        p = st.text_input(t("Password"), type="password")
        if st.form_submit_button(t("Sign in"), type="primary"):
            user = login(u, p)
            if user:
                st.session_state["user"] = user
                st.rerun()
            st.error(t("Wrong username or password, or the account is disabled or temporarily locked."))
    if st.button("🔑 " + t("Forgot password?")):
        st.switch_page(FORGOT)


def forgot_page():
    """Step 1 username + method · step 2 code / characters · step 3 new password. The page offers the same methods
    and gives the same answers for every username, so it never reveals whether an account exists."""
    st.title("🔑 " + t("Reset your password"))
    fp = st.session_state.setdefault("fp", {"step": 1})
    if fp["step"] == 1:
        name = clean_username(st.text_input(t("Username"), key="fp_user"))
        if name:
            m = account.public_methods()          # same list for every name: no hint whether the account exists
            labels = {"email": t("Code by e-mail"), "sms": t("Code by SMS"), "partial": t("Characters of my password")}
            choice = st.radio(t("Choose how to verify it is you"), m, format_func=lambda k: labels[k])
            if st.button(t("Continue"), type="primary"):
                fp.update(user=name, method=choice)
                if choice == "partial":
                    fp["step"] = 2
                    st.rerun()
                ok, why = account.send_code(name, choice, st.session_state["lang"])
                if ok or why == "method_unavailable":     # unknown user / no contact: same answer as a real send
                    fp["step"] = 2
                    fp["notice"] = "If the account exists and has this method, a code was sent."
                    st.rerun()
                st.error(t("Please wait a minute before asking for a new code.") if why == "wait"
                         else t("The code could not be sent. Try another method or contact the administrator."))
    elif fp["step"] == 2:
        if fp.get("notice"):
            st.info(t(fp["notice"]))
        if fp["method"] == "partial":
            pos = account.partial_challenge(fp["user"])
            if not pos:
                st.error(t("No recovery method is available for this account right now. Contact the administrator."))
            else:
                st.write(t("Type the characters at these positions of your current password:"))
                with st.form("partial"):
                    cols_ = st.columns(len(pos))
                    chars = [c.text_input(f"{t('Character')} {p}", max_chars=1, type="password", key=f"pc{i}")
                             for i, (c, p) in enumerate(zip(cols_, pos))]
                    if st.form_submit_button(t("Verify"), type="primary"):
                        if account.verify_partial(fp["user"], chars):
                            fp["step"] = 3
                            st.rerun()
                        st.error(t("Wrong characters. After 3 wrong attempts recovery is locked for 30 minutes."))
        else:
            with st.form("code"):
                code = st.text_input(t("Enter the 6-digit code"), max_chars=6)
                if st.form_submit_button(t("Verify"), type="primary"):
                    if account.verify_code(fp["user"], code):
                        fp["step"] = 3
                        st.rerun()
                    st.error(t("Wrong or expired code."))
    else:
        st.success(t("Verified. Choose a new password."))
        policy_hint()
        with st.form("newpw"):
            p1 = st.text_input(t("New password"), type="password")
            p2 = st.text_input(t("Confirm new password"), type="password")
            if st.form_submit_button(t("Save"), type="primary"):
                if p1 != p2:
                    st.error(t("The two passwords do not match."))
                else:
                    errs = account.reset_password(fp["user"], p1)
                    if errs:
                        show_errors(errs)
                    else:
                        st.session_state.pop("fp", None)
                        st.success(t("Password reset. You can sign in now."))
    if st.button(t("Back to sign in")):
        st.session_state.pop("fp", None)
        st.switch_page(LOGIN)


# ─────────────────────────── signed in ───────────────────────────
def change_password_form(user, forced: bool):
    if forced:
        st.warning(t("You must set your own password before continuing."))
    policy_hint()
    with st.form("chpw"):
        cur = st.text_input(t("Current password"), type="password")
        p1 = st.text_input(t("New password"), type="password")
        p2 = st.text_input(t("Confirm new password"), type="password")
        if st.form_submit_button(t("Save"), type="primary"):
            if p1 != p2:
                st.error(t("The two passwords do not match."))
            else:
                errs = account.change_password(user.username, cur, p1)
                if errs:
                    show_errors(errs)
                else:
                    sign_out()
                    st.session_state["flash"] = "Password changed. Please sign in again."
                    st.rerun()


def account_page():
    user = st.session_state["user"]
    st.title("🙍 " + t("My account"))
    st.markdown(f"**{user.name}** · {t(user.department_name)} · {t(user.role_label)}")
    st.subheader(t("Change password"))
    change_password_form(user, forced=False)
    st.subheader(t("Contact details"))
    st.caption(t("Recovery e-mail and phone are set by the administrator."))


if "user" not in st.session_state:
    if st.session_state.get("flash"):
        st.success(t(st.session_state.pop("flash")))
    LOGIN = st.Page(login_page, title=t("Sign in"), icon="🔑", url_path="login", default=True)
    FORGOT = st.Page(forgot_page, title=t("Forgot password?"), icon="❓", url_path="forgot")
    st.navigation([LOGIN, FORGOT]).run()
else:
    user = refresh(st.session_state["user"])   # disabled / password changed elsewhere -> out; role changes apply at once
    if user is None:
        sign_out()
        st.rerun()
    st.session_state["user"] = user
    with st.sidebar:
        st.markdown(f"**{user.name}**  \n{t(user.department_name)}  \n_{t(user.role_label)}_")
        st.caption(snowflake_status())
        if st.button(t("Sign out")):
            sign_out()
            st.rerun()
    if user.must_change:                        # issued password: nothing else until the user sets their own
        st.title("🔐 " + t("Change password"))
        change_password_form(user, forced=True)
    else:
        # role order = menu order (first page = the role's home page)
        pages = [st.Page(PAGES[k][2], title=t(PAGES[k][0]), icon=PAGES[k][1], url_path=k) for k in user.pages]
        pages.append(st.Page(account_page, title=t("My account"), icon="🙍", url_path="account"))
        st.navigation(pages).run()
