"""
Dashboard checks: every page renders for every role that may open it (no exception), pages outside the role are
refused, row-level scope and name masking hold, and passwords are verified.

  .venv\\Scripts\\python -m pytest tests\\test_dashboard.py -q
"""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

DASH = Path(__file__).resolve().parents[1] / "dashboard"
sys.path.insert(0, str(DASH))
from auth import PAGES, build_user, hash_password, load_access, verify_password  # noqa: E402

ACCESS = load_access()


def user_for(role):
    return build_user(f"t_{role}", {"name": f"Test {role}", "department": "data", "role": role})


def page_app(page, role, customer=None, lang="en"):
    def script(page_name, dash):
        import sys as _s
        _s.path.insert(0, dash)
        import views
        views.PAGES[page_name][2]()
    at = AppTest.from_function(script, args=(page, str(DASH)), default_timeout=120)
    at.session_state["user"] = user_for(role)
    at.session_state["lang"] = lang
    at.run()
    if customer is not None:
        at.text_input[0].input(customer).run()
    return at


CASES = [(role, page) for role, r in ACCESS["roles"].items() for page in r["pages"]]


@pytest.mark.parametrize("role,page", CASES)
def test_page_renders_for_allowed_role(role, page):
    at = page_app(page, role)
    assert not at.exception, f"{role}/{page}: {at.exception}"
    assert not any("do not have access" in e.value for e in at.error)


@pytest.mark.parametrize("role,page", [(r, p) for r in ACCESS["roles"] for p in PAGES if p not in ACCESS["roles"][r]["pages"]][:12])
def test_page_refused_outside_role(role, page):
    at = page_app(page, role)
    assert any("do not have access" in e.value for e in at.error)


def test_customer360_full_masked_and_scope():
    sys.path.insert(0, str(DASH))
    import duckdb
    con = duckdb.connect(str(DASH.parent / "warehouse" / "fintech.duckdb"), read_only=True)
    mass, name = con.execute("select customer_id, full_name from silver.stg_customers where segment = 'Mass' limit 1").fetchone()
    prem = con.execute("select customer_id from silver.stg_customers where segment = 'Premium' limit 1").fetchone()[0]
    con.close()
    shown = lambda at: " ".join(m.value for m in at.markdown)              # the profile card is HTML markdown
    at = page_app("customer360", "customer_care", mass)               # pii full
    assert not at.exception and name in shown(at)
    at = page_app("customer360", "executive", mass)                   # pii masked
    assert not at.exception and name not in shown(at) and name.split()[0][0] + "***" in shown(at)
    at = page_app("customer360", "collections_agent", prem)           # Mass only -> Premium customer invisible
    assert any("not found in your data scope" in w.value for w in at.warning)


def test_scope_sql_filters_segments():
    from data import scope_sql
    assert "segment in ('Mass')" in scope_sql(user_for("collections_agent"))
    assert "1 = 1" in scope_sql(user_for("executive"))


def test_password_hashing():
    h = hash_password("S3cret!pass")
    assert verify_password("S3cret!pass", h) and not verify_password("wrong", h) and "S3cret" not in h


# ── audit 2026-11-29 #11 ──
def test_query_without_scope_is_refused():
    from data import q
    with pytest.raises(PermissionError):
        q(user_for("executive"), "select count(*) from silver.fct_loans")
    with pytest.raises(PermissionError):                                  # metadata bypass only for data roles
        q(user_for("executive"), "select max(ingestion_time) from bronze.customers", unscoped=True)
    q(user_for("data_engineer"), "select max(ingestion_time) t from bronze.customers", unscoped=True)


def test_masked_and_none_roles_lose_quasi_identifiers():
    import pandas as pd
    from data import apply_pii
    df = pd.DataFrame([{"full_name": "Laila Peter Helmy", "birth_date": "1990-01-01", "monthly_income_egp": 9000,
                        "employment_type": "Salaried", "city": "Cairo"}])
    full = apply_pii(user_for("customer_care"), df)
    masked = apply_pii(user_for("executive"), df)
    assert list(full.columns) == list(df.columns)
    assert masked.iloc[0]["full_name"] == "L*** P*** H***" and "birth_date" not in masked and "monthly_income_egp" not in masked
    assert "full_name" not in apply_pii(user_for("retail_manager"), df)


def test_login_locks_after_five_failures(tmp_path, monkeypatch):
    import auth
    monkeypatch.setattr(auth, "ATTEMPTS", tmp_path / "attempts.json")
    monkeypatch.setattr(auth, "load_users", lambda: {"u1": {"name": "U", "department": "data", "role": "admin",
                                                            "password": hash_password("right-pass"), "active": True}})
    for _ in range(5):
        assert auth.login("u1", "wrong") is None
    assert auth.locked("u1") and auth.login("u1", "right-pass") is None      # right password refused while locked
    assert not auth.locked("u1", now=__import__("time").time() + 31 * 60)    # lock expires


def test_refresh_signs_out_disabled_user(monkeypatch):
    import auth
    u = user_for("executive")
    monkeypatch.setattr(auth, "load_users", lambda: {u.username: {"name": "x", "department": "data", "role": "risk_analyst", "active": True}})
    assert auth.refresh(u).role == "risk_analyst"                            # role change applies at once
    monkeypatch.setattr(auth, "load_users", lambda: {u.username: {"name": "x", "department": "data", "role": "executive", "active": False}})
    assert auth.refresh(u) is None


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_in_arabic(page):
    at = page_app(page, "admin", lang="ar")
    assert not at.exception, f"{page}: {at.exception}"
    assert any(any("؀" <= ch <= "ۿ" for ch in x.value) for x in at.title), f"{page}: title not Arabic"


def test_every_ui_string_has_arabic():
    import re
    from i18n import AR
    src = (DASH / "views.py").read_text(encoding="utf-8") + (DASH / "app.py").read_text(encoding="utf-8")
    keys = set(re.findall(r't\("([^"]+)"\)', src)) | set(re.findall(r"t\('([^']+)'\)", src))
    missing = sorted(k for k in keys if k not in AR)
    assert not missing, missing


# ── Data layers page (2026-12-09): team roles read Bronze / Silver / Gold with the same scope + PII rules ──
def test_layers_offer_only_the_roles_layers():
    at = page_app("layers", "ingestion_engineer")
    assert not at.exception
    assert list(at.radio[0].options) == ["Bronze", "Silver"]
    at = page_app("layers", "bi_analyst")
    assert list(at.radio[0].options) == ["Silver", "Gold"]


def test_layers_hide_personal_columns_for_pii_none():
    at = page_app("layers", "ingestion_engineer")
    at.radio[0].set_value("bronze").run()
    at.selectbox[0].set_value("customers").run()
    assert not at.exception
    shown = list(at.dataframe[0].value.columns)
    assert shown and not [c for c in shown if any(w in c.lower() for w in ("name", "phone", "email", "national", "birth"))]


def test_layers_mask_names_for_masked_roles():
    at = page_app("layers", "analytics_engineer")
    at.radio[0].set_value("silver").run()
    at.selectbox[0].set_value("stg_customers").run()
    assert not at.exception
    names = at.dataframe[0].value["full_name"].dropna().head(20)
    assert len(names) and all("***" in n for n in names)
