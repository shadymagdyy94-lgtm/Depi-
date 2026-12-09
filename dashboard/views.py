"""The dashboard pages. Each page reads only through data.q (user scope) and checks the role before drawing.
Every visible text goes through i18n.t (Arabic / English); charts use the theme palette."""
import json
from html import escape

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from auth import clean_username, load_access, load_users
from data import ROOT, apply_pii, q, safe_customer_id
from i18n import cols, t
from theme import (AMBER, BAND_COLORS, BLUE, BUCKET_COLORS, GREEN, NAVY, PURPLE, RED, TEAL, badge, gauge, info_tiles,
                   kpi_cards, pictogram)

BAND_ORDER = ["LOW", "MEDIUM", "HIGH"]
BUCKETS = ["Current", "1-30", "31-60", "61-90", "91-180", "180+"]


def nz(x, default=0):
    """0 for NULL / NaN / pd.NA (aggregates over an empty set)."""
    return default if x is None or pd.isna(x) else x


def user():
    return st.session_state["user"]


def guard(page: str):
    if not user().can(page):
        st.error(t("You do not have access to this page."))
        st.stop()


def table(df: pd.DataFrame, **kw):
    """st.dataframe with readable numbers (thousands separators, rates as %) and translated headers."""
    df = df.copy()
    cfg = dict(kw.pop("column_config", {}) or {})
    for c in df.columns:
        if df[c].dtype == object and len(df) and df[c].map(lambda v: v.__class__.__name__ == "Decimal").any():
            df[c] = pd.to_numeric(df[c], errors="coerce")
        if pd.api.types.is_float_dtype(df[c]) and c not in cfg:
            pct = any(w in c for w in ("rate", "pct", "efficiency", "ratio"))
            cfg[c] = st.column_config.NumberColumn(format="percent" if pct else "localized")
    cfg = {cols(k): v for k, v in cfg.items()}
    df = df.rename(columns={c: cols(c) for c in df.columns})
    kw.setdefault("hide_index", True)
    kw.setdefault("width", "stretch")
    st.dataframe(df, column_config=cfg, **kw)


def money(x) -> str:
    """Compact EGP: 39.8B, 512.3M, 84.1K."""
    x = float(nz(x))
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= div:
            return f"{x / div:,.1f}{unit}"
    return f"{x:,.0f}"


def download(df: pd.DataFrame, name: str):
    if user().export and not df.empty:
        st.download_button("⬇ " + t("Download CSV"), df.to_csv(index=False).encode("utf-8-sig"), f"{name}.csv", "text/csv",
                           key=f"dl_{name}")


def chart(fig, height=340):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=48, b=10), legend_title_text="")
    st.plotly_chart(fig, width="stretch")


def L(*names):
    """Translated axis / legend labels for plotly express."""
    return {n: cols(n) for n in names}


def scope_note():
    u = user()
    seg = t("all segments") if "*" in u.segments else ", ".join(u.segments)
    city = t("all governorates") if "*" in u.cities else ", ".join(u.cities)
    st.caption(f"{t('Data scope')}: **{t(u.role_label)}** · {seg} · {city} · {t('names')}: {t(u.pii)}")


# ─────────────────────────── 1. Executive ───────────────────────────
def executive():
    guard("executive")
    st.title("📊 " + t("Executive overview"))
    scope_note()
    k = q(user(), """
        select (select count(*) from silver.stg_customers where customer_id in {scope})                         as customers,
               sum(case when is_open = 1 then outstanding_balance else 0 end)                                   as portfolio,
               sum(case when is_open = 1 then overdue_amount else 0 end)                                        as overdue,
               sum(is_open)                                                                                      as open_loans,
               sum(case when is_open = 1 and (dpd >= 90 or loan_status = 'Default (NPL)') then outstanding_balance else 0 end)
                 / nullif(sum(case when is_open = 1 then outstanding_balance else 0 end), 0)                    as npl_ratio,
               avg(is_default::double)                                                                           as default_rate,
               sum(case when loan_status = 'Written Off' then outstanding_balance else 0 end)                   as written_off,
               sum(loan_amount_egp)                                                                              as disbursed,
               count(*)                                                                                          as loans
        from silver.fct_loans where customer_id in {scope}""").iloc[0]
    rec = nz(q(user(), "select sum(recovered_amount) / nullif(sum(amount_due), 0) as r from silver.fct_collections "
                       "where customer_id in {scope}").iloc[0]["r"])
    kpi_cards([(t("Customers"), f"{int(k.customers):,}", "👥", "blue"),
               (t("Open portfolio (EGP)"), money(k.portfolio), "💼", "teal", t("Outstanding principal of open loans")),
               (t("Overdue (EGP)"), money(k.overdue), "⏰", "amber", t("On open loans")),
               (t("Open loans"), f"{int(nz(k.open_loans)):,}", "📄", "purple", f"{t('of')} {int(k.loans):,} {t('loans')}"),
               (t("Disbursed (EGP)"), money(k.disbursed), "💸", "navy"),
               (t("Written-off balance (EGP)"), money(k.written_off), "🗑️", "red"),
               (t("Default rate"), f"{nz(k.default_rate):.1%}", "⚠️", "pink"),
               (t("Recovery rate"), f"{rec:.1%}", "♻️", "green")])
    dr = nz(k.default_rate)
    info_tiles([(f"1 / {round(1 / dr) if dr else '—'}", pictogram(dr, "🟥", "🟩"), t("loans ended in default"), RED),
                (f"{rec:.0%}", pictogram(rec, "🟩", "⬜"), t("of overdue amounts were recovered"), GREEN),
                (money(nz(k.portfolio) / max(int(nz(k.open_loans)), 1)), "💳", t("average open balance per loan (EGP)"), BLUE)])
    g1, g2, g3 = st.columns(3)
    with g1:
        st.plotly_chart(gauge(nz(k.npl_ratio) * 100, t("NPL ratio"), 10, [((0, 3), "#DCFCE7"), ((3, 6), "#FEF3C7"), ((6, 10), "#FECACA")]),
                        width="stretch")
    with g2:
        st.plotly_chart(gauge(rec * 100, t("Recovery rate"), 100, [((0, 20), "#FECACA"), ((20, 50), "#FEF3C7"), ((50, 100), "#DCFCE7")]),
                        width="stretch")
    with g3:
        st.plotly_chart(gauge(dr * 100, t("Default rate"), 20, [((0, 5), "#DCFCE7"), ((5, 10), "#FEF3C7"), ((10, 20), "#FECACA")]),
                        width="stretch")
    c1, c2 = st.columns([3, 2])
    with c1:
        d = q(user(), """select date_trunc('month', d.full_date) as month, sum(l.loan_amount_egp) as disbursed, count(*) as loans
                         from silver.fct_loans l join silver.dim_date d on d.date_sk = l.disbursement_date_sk
                         where l.customer_id in {scope} group by 1 order by 1""")
        fig = px.area(d, x="month", y="disbursed", title=t("Disbursements per month (EGP)"), labels=L("month", "disbursed"))
        fig.update_traces(line_color=BLUE, fillcolor="rgba(21,101,192,.25)")
        chart(fig)
    with c2:
        d = q(user(), """select risk_band, count(*) as customers from silver.dim_customer_history
                         where is_current = 1 and customer_id in {scope} group by 1""")
        chart(px.pie(d, names="risk_band", values="customers", hole=.55, color="risk_band", color_discrete_map=BAND_COLORS,
                     title=t("Customers by current risk band")))
    c3, c4 = st.columns(2)
    with c3:
        d = q(user(), """select c.segment, l.product_type, sum(l.outstanding_balance) as balance from silver.fct_loans l
                         join silver.stg_customers c using (customer_id)
                         where l.is_open = 1 and l.customer_id in {scope} group by 1, 2""")
        fig = px.treemap(d, path=["segment", "product_type"], values="balance", color="segment",
                         title=t("Open portfolio: segment → product"))
        chart(fig, 380)
    with c4:
        d = q(user(), """select dpd_bucket, sum(outstanding_balance) as balance from silver.fct_loans
                         where is_open = 1 and customer_id in {scope} group by 1""")
        chart(px.bar(d, x="dpd_bucket", y="balance", color="dpd_bucket", color_discrete_map=BUCKET_COLORS,
                     category_orders={"dpd_bucket": BUCKETS}, title=t("Open balance by DPD bucket"), labels=L("dpd_bucket", "balance")), 380)
    d = q(user(), """select c.city, count(distinct c.customer_id) as customers, sum(l.outstanding_balance) as balance,
                            sum(l.overdue_amount) as overdue
                     from silver.stg_customers c left join silver.fct_loans l on l.customer_id = c.customer_id and l.is_open = 1
                     where c.customer_id in {scope} group by 1 order by balance desc nulls last""")
    st.subheader("🗺️ " + t("By governorate"))
    chart(px.bar(d.sort_values("balance"), y="city", x="balance", orientation="h", color="overdue", color_continuous_scale="Reds",
                 labels=L("city", "balance", "overdue")), 520)
    table(d)
    download(d, "executive_by_governorate")


# ─────────────────────────── 2. Customer 360 ───────────────────────────
def customer360():
    guard("customer360")
    st.title("👤 " + t("Customer 360"))
    scope_note()
    if user().pii == "none":
        st.info(t("Your role sees aggregated data only (no single-customer view)."))
        return
    c1, c2 = st.columns([1, 2])
    with c1:
        cid = safe_customer_id(st.text_input(t("Customer ID"), placeholder="CUST0039146"))
    with c2:
        if user().pii == "full":
            name = st.text_input(t("…or search by name (min. 3 letters)"))
            if len(name.strip()) >= 3:
                hits = q(user(), "select customer_id, full_name, segment, city from silver.stg_customers "
                                 "where customer_id in {scope} and full_name ilike ? limit 50", (f"%{name.strip()}%",))
                table(hits, height=180)
    if not cid:
        st.caption(t("Enter a customer ID (format CUST + 7 digits)."))
        return
    p = q(user(), """select customer_id, full_name, gender, birth_date, city, segment, employment_type, monthly_income_egp,
                            join_date, kyc_status, credit_score, risk_band, borrower_category
                     from silver.stg_customers where customer_id = ? and customer_id in {scope}""", (cid,))
    if p.empty:
        st.warning(t("Customer not found in your data scope."))
        return
    p = apply_pii(user(), p)
    r = p.iloc[0]
    lim = nz(q(user(), "select sum(credit_limit_egp) l from silver.dim_limit_history where is_current = 1 and customer_id = ? "
                       "and customer_id in {scope}", (cid,)).iloc[0]["l"])
    ln = q(user(), "select count(*) filter (where is_open = 1) a, sum(outstanding_balance) filter (where is_open = 1) e, "
                   "sum(overdue_amount) filter (where is_open = 1) o, max(is_default) d from silver.fct_loans "
                   "where customer_id = ? and customer_id in {scope}", (cid,)).iloc[0]
    name = escape(str(r.get("full_name", cid)))        # source values are escaped before going into HTML
    st.markdown(f'<div class="profile"><div class="avatar">{name[0]}</div><div><h3 style="margin:0">{name}</h3>'
                f'<div>{escape(cid)} · {escape(str(r.city))} · {escape(t(r.segment))}</div>'
                f'<div>{badge(t(r.risk_band), BAND_COLORS.get(r.risk_band, NAVY))}{badge(f"{t("Score")} {int(r.credit_score)}", PURPLE)}'
                f'{badge(t(r.borrower_category), TEAL)}{badge(t(r.kyc_status), BLUE)}</div></div></div>', unsafe_allow_html=True)
    util = nz(ln.e) / lim if lim else None
    kpi_cards([(t("Credit limit (EGP)"), money(lim), "🎚️", "blue"), (t("Open loans"), int(nz(ln.a)), "📄", "purple"),
               (t("Exposure (EGP)"), money(ln.e), "💼", "teal"), (t("Overdue (EGP)"), money(ln.o), "⏰", "amber" if nz(ln.o) else "green")])
    if util is not None:
        st.progress(min(util, 1.0), text=f"{t('Limit utilization')}: {util:.0%}")
    with st.expander(t("Profile"), expanded=False):
        table(p.T.reset_index().rename(columns={"index": "field", 0: "value"}))
    t1, t2, t3, t4, t5 = st.tabs([t("Risk history (SCD2)"), t("Limit history"), t("Loans"), t("Installments"), t("Collections")])
    with t1:
        h = q(user(), """select version_no, risk_band, credit_score, segment, full_name, valid_from, valid_to, is_current, record_source
                         from silver.dim_customer_history where customer_id = ? and customer_id in {scope} order by version_no""", (cid,))
        h = apply_pii(user(), h)
        fig = px.line(h, x="valid_from", y="credit_score", markers=True, title=t("Credit score over time"), labels=L("valid_from", "credit_score"))
        fig.add_hrect(y0=680, y1=850, fillcolor=GREEN, opacity=.08, line_width=0)
        fig.add_hrect(y0=580, y1=680, fillcolor=AMBER, opacity=.08, line_width=0)
        fig.add_hrect(y0=300, y1=580, fillcolor=RED, opacity=.08, line_width=0)
        fig.update_traces(line_color=PURPLE)
        chart(fig, 300)
        table(h)
    with t2:
        lh = q(user(), """select limit_type, credit_limit_egp, change_reason, valid_from, valid_to, is_current
                          from silver.dim_limit_history where customer_id = ? and customer_id in {scope}
                          order by limit_type, valid_from""", (cid,))
        if not lh.empty:
            fig = px.line(lh, x="valid_from", y="credit_limit_egp", color="limit_type", line_shape="hv", markers=True,
                          title=t("Credit limit history"), labels=L("valid_from", "credit_limit_egp", "limit_type"))
            chart(fig, 280)
        table(lh)
    with t3:
        table(q(user(), """select loan_id, product_type, loan_amount_egp, tenor_months, loan_status, dpd, dpd_bucket,
                                  outstanding_balance, overdue_amount, is_default
                           from silver.fct_loans where customer_id = ? and customer_id in {scope}""", (cid,)))
    with t4:
        ins = q(user(), """select loan_id, installment_no, due_date, paid_date, amount_due, amount_paid, days_past_due, status
                           from silver.fct_installments where customer_id = ? and customer_id in {scope}
                           order by loan_id, installment_no""", (cid,))
        if not ins.empty:
            chart(px.scatter(ins, x="due_date", y="days_past_due", color="status", symbol="loan_id", title=t("Installments timeline"),
                             color_discrete_map={"Paid On Time": GREEN, "Paid Late": AMBER, "Partially Paid": PURPLE, "Overdue": RED},
                             labels=L("due_date", "days_past_due", "status", "loan_id")), 300)
        table(ins, height=320)
    with t5:
        table(q(user(), """select collection_date, loan_id, bucket, dpd_at_action, action, amount_due, recovered_amount, agent_id
                           from silver.fct_collections where customer_id = ? and customer_id in {scope}
                           order by collection_date desc""", (cid,)))


# ─────────────────────────── 3. Lending ───────────────────────────
def lending():
    guard("lending")
    st.title("💳 " + t("Loan portfolio — Lending / Credit"))
    scope_note()
    prods = q(user(), "select distinct product_type from silver.fct_loans where customer_id in {scope} order by 1")["product_type"].tolist()
    sel = st.multiselect(t("Products"), prods, default=prods, format_func=t)
    if not sel:
        return
    marks = ", ".join("?" for _ in sel)
    k = q(user(), f"""select count(*) n, sum(loan_amount_egp) disbursed, sum(outstanding_balance) filter (where is_open = 1) bal,
                             avg(interest_rate) rate, avg(tenor_months) tenor, avg(is_default::double) dflt
                      from silver.fct_loans where product_type in ({marks}) and customer_id in {{scope}}""", tuple(sel)).iloc[0]
    kpi_cards([(t("Loans"), f"{int(k.n):,}", "📄", "blue"), (t("Disbursed (EGP)"), money(k.disbursed), "💸", "navy"),
               (t("Open balance (EGP)"), money(k.bal), "💼", "teal"), (t("Avg rate"), f"{nz(k.rate):.2%}", "📈", "purple"),
               (t("Avg tenor (months)"), f"{nz(k.tenor):.0f}", "🗓️", "amber"), (t("Default rate"), f"{nz(k.dflt):.1%}", "⚠️", "red")], per_row=6)
    c1, c2 = st.columns(2)
    with c1:
        d = q(user(), f"""select product_type, loan_status, count(*) loans from silver.fct_loans
                          where product_type in ({marks}) and customer_id in {{scope}} group by 1, 2""", tuple(sel))
        chart(px.sunburst(d, path=["product_type", "loan_status"], values="loans", title=t("Loans: product → status")), 400)
    with c2:
        d = q(user(), f"""select year(d.full_date) as cohort, product_type, avg(is_default::double) as default_rate
                          from silver.fct_loans l join silver.dim_date d on d.date_sk = l.disbursement_date_sk
                          where product_type in ({marks}) and customer_id in {{scope}} group by 1, 2 order by 1""", tuple(sel))
        m = d.pivot(index="product_type", columns="cohort", values="default_rate")
        chart(px.imshow(m, text_auto=".1%", color_continuous_scale="RdYlGn_r", aspect="auto",
                        title=t("Default rate heatmap: product × disbursement year"), labels=dict(x=cols("cohort"), y=cols("product_type"), color="%")), 400)
    c3, c4 = st.columns(2)
    with c3:
        d = q(user(), f"""select dpd_bucket, product_type, sum(outstanding_balance) balance from silver.fct_loans
                          where is_open = 1 and product_type in ({marks}) and customer_id in {{scope}} group by 1, 2""", tuple(sel))
        chart(px.bar(d, x="dpd_bucket", y="balance", color="product_type", category_orders={"dpd_bucket": BUCKETS},
                     title=t("Open balance by DPD bucket"), labels=L("dpd_bucket", "balance", "product_type")))
    with c4:
        d = q(user(), f"""select date_trunc('month', due_date) as month, sum(amount_due) due, sum(amount_paid) paid
                          from silver.fct_installments i where due_date <= (select max(cast(extract_date as date)) from bronze.customers)
                          and loan_id in (select loan_id from silver.fct_loans where product_type in ({marks}))
                          and customer_id in {{scope}} group by 1 order by 1""", tuple(sel))
        d["collection_efficiency"] = d["paid"] / d["due"]
        fig = px.line(d, x="month", y="collection_efficiency", title=t("Installments paid ÷ due per month"), labels=L("month", "collection_efficiency"))
        fig.update_traces(line_color=TEAL, line_width=3)
        fig.update_yaxes(tickformat=".0%")
        chart(fig)
    d = q(user(), f"""select product_type, count(*) loans, sum(loan_amount_egp) disbursed, avg(loan_amount_egp) avg_ticket,
                             sum(outstanding_balance) filter (where is_open = 1) open_balance, sum(overdue_amount) filter (where is_open = 1) overdue,
                             avg(is_default::double) default_rate
                      from silver.fct_loans where product_type in ({marks}) and customer_id in {{scope}} group by 1 order by 3 desc""", tuple(sel))
    st.subheader("📋 " + t("Product summary"))
    table(d)
    download(d, "lending_product_summary")


# ─────────────────────────── 4. Collections ───────────────────────────
def collections():
    guard("collections")
    st.title("📞 " + t("Collections"))
    scope_note()
    k = q(user(), """select count(*) actions, sum(amount_due) due, sum(recovered_amount) rec, count(distinct loan_id) loans
                     from silver.fct_collections where customer_id in {scope}""").iloc[0]
    rate = nz(k.rec) / nz(k.due, 1)
    kpi_cards([(t("Actions"), f"{int(k.actions):,}", "📞", "blue"), (t("Loans in collections"), f"{int(nz(k.loans)):,}", "📂", "purple"),
               (t("Amount due (EGP)"), money(k.due), "🧾", "amber"), (t("Recovered (EGP)"), money(k.rec), "♻️", "green")])
    g1, g2 = st.columns([1, 2])
    with g1:
        st.plotly_chart(gauge(rate * 100, t("Recovery rate"), 100, [((0, 20), "#FECACA"), ((20, 50), "#FEF3C7"), ((50, 100), "#DCFCE7")]),
                        width="stretch")
    with g2:
        d = q(user(), """select bucket, count(*) actions from silver.fct_collections where customer_id in {scope} group by 1""")
        d["bucket"] = pd.Categorical(d["bucket"], BUCKETS[1:], ordered=True)
        d = d.sort_values("bucket")
        fig = go.Figure(go.Funnel(y=[t(b) for b in d["bucket"].astype(str)], x=d["actions"], textinfo="value+percent initial",
                                  marker=dict(color=[BUCKET_COLORS[b] for b in d["bucket"].astype(str)])))
        fig.update_layout(title=t("Collection actions by DPD bucket"))
        chart(fig, 260)
    c1, c2 = st.columns(2)
    with c1:
        d = q(user(), """select bucket, sum(recovered_amount) / nullif(sum(amount_due), 0) recovery_rate, count(*) actions
                         from silver.fct_collections where customer_id in {scope} group by 1""")
        fig = px.bar(d, x="bucket", y="recovery_rate", text_auto=".0%", color="bucket", color_discrete_map=BUCKET_COLORS,
                     category_orders={"bucket": BUCKETS[1:]}, title=t("Recovery rate by bucket"), labels=L("bucket", "recovery_rate"))
        fig.update_yaxes(tickformat=".0%")
        chart(fig)
    with c2:
        d = q(user(), """select action, sum(recovered_amount) / nullif(sum(amount_due), 0) recovery_rate, count(*) actions
                         from silver.fct_collections where customer_id in {scope} group by 1 order by 2 desc""")
        fig = px.bar(d, y="action", x="recovery_rate", text_auto=".0%", orientation="h", color="recovery_rate",
                     color_continuous_scale="Teal", title=t("Recovery rate by action"), labels=L("action", "recovery_rate"))
        fig.update_xaxes(tickformat=".0%")
        chart(fig)
    d = q(user(), """select date_trunc('week', collection_date) as week, sum(amount_due) due, sum(recovered_amount) recovered
                     from silver.fct_collections where customer_id in {scope} group by 1 order by 1""")
    fig = go.Figure([go.Scatter(x=d["week"], y=d["due"], name=cols("due"), fill="tozeroy", line=dict(color=AMBER)),
                     go.Scatter(x=d["week"], y=d["recovered"], name=cols("recovered"), fill="tozeroy", line=dict(color=GREEN))])
    fig.update_layout(title=t("Weekly amount due vs recovered (EGP)"))
    chart(fig, 300)
    st.subheader("🏆 " + t("Agent performance"))
    d = q(user(), """select agent_id, count(*) actions, sum(amount_due) due, sum(recovered_amount) recovered,
                            sum(recovered_amount) / nullif(sum(amount_due), 0) recovery_rate
                     from silver.fct_collections where customer_id in {scope} group by 1 order by recovery_rate desc""")
    top = d.head(15).sort_values("recovery_rate")
    fig = px.bar(top, y="agent_id", x="recovery_rate", orientation="h", color="recovery_rate", color_continuous_scale="Greens",
                 text_auto=".0%", title=t("Top 15 agents by recovery rate"), labels=L("agent_id", "recovery_rate"))
    fig.update_xaxes(tickformat=".0%")
    chart(fig, 420)
    table(d, height=300)
    download(d, "collections_agents")
    st.subheader("📌 " + t("Work list — open loans with DPD ≥ 30"))
    w = q(user(), """select l.loan_id, l.customer_id, c.full_name, c.city, l.product_type, l.dpd, l.dpd_bucket, l.overdue_amount,
                            l.outstanding_balance
                     from silver.fct_loans l join silver.stg_customers c using (customer_id)
                     where l.is_open = 1 and l.dpd >= 30 and l.customer_id in {scope} order by l.dpd desc limit 500""")
    w = apply_pii(user(), w)
    table(w, height=320)
    download(w, "collections_worklist")


# ─────────────────────────── 5. Risk ───────────────────────────
def risk():
    guard("risk")
    st.title("⚠️ " + t("Risk analytics"))
    scope_note()
    s = q(user(), """select avg(credit_score) avg_score, count(*) filter (where risk_band = 'HIGH') high,
                            count(*) n from silver.stg_customers where customer_id in {scope}""").iloc[0]
    g1, g2 = st.columns([1, 2])
    with g1:
        st.plotly_chart(gauge(nz(s.avg_score), t("Average credit score"), 850, [((300, 580), "#FECACA"), ((580, 680), "#FEF3C7"),
                                                                                 ((680, 850), "#DCFCE7")], suffix="", fmt=".0f"),
                        width="stretch")
        info_tiles([(f"{nz(s.high) / max(int(s.n), 1):.1%}", pictogram(nz(s.high) / max(int(s.n), 1)), t("of customers are HIGH risk"), RED)])
    with g2:
        d = q(user(), "select credit_score, risk_band from silver.stg_customers where customer_id in {scope}")
        chart(px.histogram(d, x="credit_score", color="risk_band", nbins=55, color_discrete_map=BAND_COLORS,
                           category_orders={"risk_band": BAND_ORDER}, title=t("Credit score distribution"), labels=L("credit_score", "risk_band")))
    d = q(user(), """select c.risk_band, avg(l.is_default::double) default_rate, count(*) loans
                     from silver.fct_loans l join silver.stg_customers c using (customer_id)
                     where l.customer_id in {scope} group by 1""")
    fig = px.bar(d, x="risk_band", y="default_rate", text_auto=".1%", color="risk_band", color_discrete_map=BAND_COLORS,
                 category_orders={"risk_band": BAND_ORDER}, title=t("Default rate by current risk band"), labels=L("risk_band", "default_rate"))
    fig.update_yaxes(tickformat=".0%")
    chart(fig, 300)
    mig = q(user(), """select prev_band as from_band, risk_band as to_band, date_trunc('month', valid_from) as month, count(*) n
                       from (select customer_id, risk_band, valid_from,
                                    lag(risk_band) over (partition by customer_id order by version_no) prev_band
                             from silver.dim_customer_history where customer_id in {scope}) v
                       where prev_band is not null and prev_band <> risk_band group by 1, 2, 3""")
    st.subheader("🔀 " + t("Risk migration"))
    if mig.empty:
        st.info(t("No band changes in the history yet."))
        return
    rank = {b: i for i, b in enumerate(BAND_ORDER)}
    mig["direction"] = mig.apply(lambda r: "worsened" if rank[r.to_band] > rank[r.from_band] else "improved", axis=1)
    agg = mig.groupby(["from_band", "to_band"], as_index=False)["n"].sum()
    nodes = [f"{t(b)} ←" for b in BAND_ORDER] + [f"→ {t(b)}" for b in BAND_ORDER]
    fig = go.Figure(go.Sankey(node=dict(label=nodes, color=[BAND_COLORS[b] for b in BAND_ORDER] * 2, pad=24),
                              link=dict(source=[rank[f] for f in agg.from_band], target=[3 + rank[x] for x in agg.to_band],
                                        value=agg.n, color=["rgba(239,68,68,.35)" if rank[x] > rank[f] else "rgba(16,185,129,.35)"
                                                            for f, x in zip(agg.from_band, agg.to_band)])))
    fig.update_layout(title=t("Risk migration flows (from → to)"))
    c3, c4 = st.columns(2)
    with c3:
        chart(fig, 380)
    with c4:
        tt = mig.groupby(["month", "direction"], as_index=False)["n"].sum()
        tt["direction"] = tt["direction"].map(t)
        chart(px.bar(tt, x="month", y="n", color="direction", barmode="group",
                     color_discrete_map={t("worsened"): RED, t("improved"): GREEN}, title=t("Migrations per month"),
                     labels=L("month", "n", "direction")), 380)
    d = mig.groupby(["from_band", "to_band", "direction"], as_index=False)["n"].sum().sort_values("n", ascending=False)
    table(d)
    download(d, "risk_migrations")


# ─────────────────────────── 6. Retail & payments ───────────────────────────
def retail():
    guard("retail")
    st.title("🏦 " + t("Retail banking & payments"))
    scope_note()
    k = q(user(), """select (select count(*) from silver.stg_accounts where status = 'Active' and customer_id in {scope}) acc,
                            (select sum(current_balance) from silver.stg_accounts where status = 'Active' and customer_id in {scope}) bal,
                            (select count(*) from silver.stg_cards where status = 'Active' and customer_id in {scope}) cards,
                            (select count(*) from silver.stg_transactions where customer_id in {scope}) tx,
                            (select avg(case when status = 'Completed' then 1.0 else 0 end) from silver.stg_transactions
                             where customer_id in {scope}) ok""").iloc[0]
    kpi_cards([(t("Active accounts"), f"{int(k.acc):,}", "🏦", "blue"), (t("Deposits (EGP)"), money(k.bal), "💰", "green", t("Balance of active accounts")),
               (t("Active cards"), f"{int(k.cards):,}", "💳", "purple"), (t("Transactions"), f"{int(k.tx):,}", "🔁", "teal",
                                                                          f"{nz(k.ok):.1%} {t('completed')}")])
    c1, c2 = st.columns([3, 2])
    with c1:
        d = q(user(), """select date_trunc('month', transaction_ts) as month, channel, sum(amount_egp) amount
                         from silver.stg_transactions where status = 'Completed' and customer_id in {scope} group by 1, 2 order by 1""")
        chart(px.area(d, x="month", y="amount", color="channel", title=t("Completed transaction value by channel (EGP)"),
                      labels=L("month", "amount", "channel")))
    with c2:
        d = q(user(), """select transaction_type, sum(amount_egp) amount from silver.stg_transactions
                         where customer_id in {scope} group by 1 order by 2 desc""")
        chart(px.pie(d, names="transaction_type", values="amount", hole=.5, title=t("Value by transaction type")))
    c3, c4 = st.columns(2)
    with c3:
        d = q(user(), "select account_type, status, count(*) n from silver.stg_accounts where customer_id in {scope} group by 1, 2")
        chart(px.sunburst(d, path=["account_type", "status"], values="n", title=t("Accounts: type → status")), 360)
    with c4:
        d = q(user(), "select card_type, status, count(*) n from silver.stg_cards where customer_id in {scope} group by 1, 2")
        chart(px.sunburst(d, path=["card_type", "status"], values="n", title=t("Cards: type → status")), 360)
    d = q(user(), """select merchant_category, count(*) n, sum(amount_egp) amount from silver.stg_transactions
                     where merchant_category is not null and customer_id in {scope} group by 1 order by 3 desc""")
    st.subheader("🛍️ " + t("Spend by merchant category"))
    chart(px.treemap(d, path=["merchant_category"], values="amount", color="amount", color_continuous_scale="Blues"), 320)
    table(d)
    download(d, "retail_merchant_categories")


# ─────────────────────────── 7. Data quality ───────────────────────────
def data_quality():
    guard("data_quality")
    st.title("🧪 " + t("Data quality & pipeline"))
    log = ROOT / "lake" / "_audit" / "bronze_load_log.csv"
    if log.exists():
        lg = pd.read_csv(log)
        bad = int((~lg["status"].isin(["loaded", "skipped_exists"])).sum())
        kpi_cards([(t("Loads"), len(lg), "📥", "blue"), (t("Last extract"), str(lg["extract_date"].max()), "🗓️", "teal"),
                   (t("Failed / mismatched"), bad, "❌" if bad else "✅", "red" if bad else "green")])
        st.subheader(t("Bronze loads"))
        table(lg.drop(columns=[c for c in ("source_sha256", "source_path") if c in lg]))
    counts = q(user(), """select 'bronze' layer, table_name, estimated_size rows from duckdb_tables() where schema_name = 'bronze'
                          union all select 'silver', table_name, estimated_size from duckdb_tables() where schema_name = 'silver'""", unscoped=True)
    st.subheader(t("Tables in the warehouse"))
    chart(px.bar(counts[counts["rows"] > 0].sort_values("rows"), y="table_name", x="rows", color="layer", orientation="h", log_x=True,
                 color_discrete_map={"bronze": "#CD7F32", "silver": "#64748B"}, labels=L("table_name", "rows", "layer")), 520)
    rej = q(user(), """select 'customers' t, count(*) n from silver.stg_customers__rejected union all
                       select 'loans', count(*) from silver.stg_loans__rejected union all
                       select 'installments', count(*) from silver.stg_installments__rejected union all
                       select 'collections', count(*) from silver.stg_collections__rejected""", unscoped=True)
    st.subheader(t("Quarantined rows"))
    table(rej)
    rr = ROOT / "dbt" / "target" / "run_results.json"
    if rr.exists():
        res = json.loads(rr.read_text(encoding="utf-8"))
        r = pd.DataFrame([{"node": x["unique_id"].split(".", 2)[-1], "status": x["status"], "seconds": round(x["execution_time"], 2),
                           "failures": x.get("failures")} for x in res["results"]])
        st.subheader(f"{t('Last dbt run')} — {res['metadata']['generated_at'][:19]} UTC")
        sc = r["status"].value_counts().reset_index()
        chart(px.pie(sc, names="status", values="count", hole=.55, color="status",
                     color_discrete_map={"pass": GREEN, "success": GREEN, "warn": AMBER, "fail": RED, "error": RED}), 260)
        table(r, height=300)
    f = q(user(), "select max(ingestion_time) t from bronze.customers", unscoped=True).iloc[0]["t"]
    st.caption(f"{t('Bronze freshness: last ingestion')} {f} ({t('warn after 24 h, error after 26 h')}).")


# ─────────────────────────── 8. Admin ───────────────────────────
def admin():
    guard("admin")
    st.title("🔐 " + t("Users & permissions"))
    a = load_access()
    if user().execute:
        st.caption(t("Read + execute: you can add and change users here. Every change is recorded in the audit log."))
    else:
        st.caption(t("Edit dashboard/config/access.yaml (departments, roles) and use dashboard/manage_users.py (users). Read-only here."))
    st.subheader(t("Users"))
    table(pd.DataFrame([{"username": k, "name": u["name"], "department": u["department"], "role": u["role"],
                         "email": "✔" if u.get("email") else "", "phone": "✔" if u.get("phone") else "",
                         "active": u.get("active", True)} for k, u in sorted(load_users().items())]))
    if user().execute:
        manage_users_ui(a)
    st.subheader(t("Roles"))
    table(pd.DataFrame([{"role": k, "label": t(r["label"]), "pages": ", ".join(t(PAGES[p][0]) for p in r["pages"]),
                         "segments": ", ".join(r["segments"]), "cities": ", ".join(r["cities"]), "names": t(r["pii"]),
                         "export": r["export"], "admin": r["admin"], "execute": bool(r.get("execute", False)),
                         "jobs": "all" if r.get("execute") else ", ".join(r.get("jobs", []))}
                        for k, r in a["roles"].items()]))
    st.subheader(t("Departments"))
    table(pd.DataFrame([{"key": k, "name": t(v["name"])} for k, v in a["departments"].items()]))


def manage_users_ui(a):
    """Add / change users (execute permission). Your own account cannot be disabled, deleted or demoted here, so an
    administrator can never lock themselves out."""
    import account
    import ops
    from auth import save_users
    from manage_users import new_password
    me = user().username
    roles = list(a["roles"])
    depts = list(a["departments"])
    st.subheader("✏️ " + t("Change users"))
    tab_add, tab_edit = st.tabs([t("Add user"), t("Edit user")])
    with tab_add:
        with st.form("add_user", clear_on_submit=True):
            c1, c2 = st.columns(2)
            uname = clean_username(c1.text_input(t("Username")))
            full = c2.text_input(t("Full name")).strip()
            dept = c1.selectbox(t("Department"), depts, format_func=lambda d: t(a["departments"][d]["name"]))
            role = c2.selectbox(t("Role"), roles, format_func=lambda r: t(a["roles"][r]["label"]))
            if st.form_submit_button(t("Add user"), type="primary"):
                users = load_users()
                if not uname.isalnum() or not full:
                    st.error(t("Username: letters and digits only; full name is required."))
                elif uname in users:
                    st.error(t("This username already exists."))
                else:
                    pw = new_password()
                    users[uname] = {"name": full, "department": dept, "role": role, "password": "", "active": True}
                    save_users(users)
                    account.set_password(uname, pw, must_change=True)
                    ops.audit(me, "user:add", f"{uname} role={role} dept={dept}")
                    st.success(f"{t('User created. One-time password (shown once, must be changed at first sign-in):')} {pw}")
    with tab_edit:
        users = load_users()
        who = st.selectbox(t("User"), sorted(users), key="edit_who")
        u = users[who]
        own = who == me
        st.caption(f"{u['name']} · {t(a['departments'].get(u['department'], {'name': u['department']})['name'])} · "
                   f"{t(a['roles'][u['role']]['label'])} · {t('active') if u.get('active', True) else t('disabled')}")
        c1, c2 = st.columns(2)
        with c1.form("role_form"):
            new_role = st.selectbox(t("Role"), roles, index=roles.index(u["role"]),
                                    format_func=lambda r: t(a["roles"][r]["label"]), disabled=own)
            new_dept = st.selectbox(t("Department"), depts, index=depts.index(u["department"]) if u["department"] in depts else 0,
                                    format_func=lambda d: t(a["departments"][d]["name"]))
            if st.form_submit_button(t("Save role and department")):
                users = load_users()
                users[who]["department"] = new_dept
                if not own:
                    users[who]["role"] = new_role
                save_users(users)
                ops.audit(me, "user:role", f"{who} role={users[who]['role']} dept={new_dept}")
                st.success(t("Saved."))
        with c2.form("contact_form"):
            email = st.text_input(t("Recovery e-mail"), value=u.get("email", ""))
            phone = st.text_input(t("Recovery phone (+20...)"), value=u.get("phone", ""))
            if st.form_submit_button(t("Save contact")):
                if email and "@" not in email:
                    st.error(t("Invalid e-mail."))
                elif phone and not (phone.startswith("+") and phone[1:].isdigit()):
                    st.error(t("Phone must be in international format, e.g. +201001234567."))
                else:
                    users = load_users()
                    for field, value in (("email", email.strip()), ("phone", phone.strip())):
                        if value:
                            users[who][field] = value
                        else:
                            users[who].pop(field, None)
                    save_users(users)
                    ops.audit(me, "user:contact", who)
                    st.success(t("Saved."))
        b1, b2, b3 = st.columns(3)
        if b1.button(t("Reset password"), key="reset_pw"):
            pw = new_password()
            account.set_password(who, pw, must_change=True)
            ops.audit(me, "user:reset_password", who)
            st.success(f"{t('New one-time password (shown once):')} {pw}")
        active = u.get("active", True)
        if b2.button(t("Disable") if active else t("Enable"), key="toggle_active", disabled=own):
            users = load_users()
            users[who]["active"] = not active
            save_users(users)
            ops.audit(me, "user:disable" if active else "user:enable", who)
            st.rerun()
        sure = b3.checkbox(t("Yes, delete this user"), key="del_sure", disabled=own)
        if b3.button(t("Delete user"), key="del_user", disabled=own or not sure, type="primary"):
            users = load_users()
            users.pop(who, None)
            save_users(users)
            ops.audit(me, "user:delete", who)
            st.rerun()
        if own:
            st.info(t("Your own account cannot be disabled, deleted or given another role here."))


# ─────────────────────────── 9. Operations (execute) ───────────────────────────
def operations():
    guard("operations")
    import ops
    st.title("⚙️ " + t("Operations"))
    keys = [k for k in ops.JOBS if user().can_run(k)]          # 2026-12-09: each role sees only its own jobs
    if not keys:
        st.error(t("You do not have access to this page."))
        st.stop()
    st.caption(t("Runs the data pipeline on this machine. One job at a time; pages may be slow while a job writes the warehouse."))
    busy = ops.running()
    if busy:
        st.warning(f"{t('A job is running:')} {t(ops.JOBS[busy['job']][0])} · {busy['user']}")
    job = st.radio(t("Job"), keys, format_func=lambda k: t(ops.JOBS[k][0]))
    if st.button("▶️ " + t("Run"), type="primary", disabled=busy is not None):
        if not user().can_run(job):                              # re-checked on the server at the click
            st.error(t("You do not have access to this page."))
            st.stop()
        box = st.empty()
        lines = []

        def show(line):
            lines.append(line)
            box.code("\n".join(lines[-40:]), language=None)
        with st.spinner(t("Running…")):
            try:
                ok, log = ops.run_job(job, user().username, show)
            except RuntimeError:
                st.warning(t("Another job is already running. Try again when it finishes."))
                st.stop()
        st.cache_data.clear()                      # pages show the new data at once
        (st.success if ok else st.error)(f"{t('Finished') if ok else t('Failed')} — {t('log')}: {log.name}")
    st.subheader(t("Audit log"))
    rows = ops.read_audit()
    if not user().admin:                                         # user changes are for admins only
        rows = [r for r in rows if str(r.get("action", "")).startswith("job:")]
    if rows:
        table(pd.DataFrame(rows))
    else:
        st.caption(t("No actions yet."))


# ─────────────────────────── 11. Lending portfolio report (Snowflake Gold) ───────────────────────────
# Shady 2026-12-07: reports on the data the team built in Snowflake (Abdelrahman's Gold layer), refreshed from Gold
# automatically (sfdata.ensure_fresh). Read through sfdata.sq, which applies the role's segments / governorates.
# Standard credit-risk views: portfolio quality (NPL, PAR), IFRS 9 staging, vintages, score validation, collections,
# risk migration, limit utilisation, concentration — the questions a lender's risk committee asks first.
STAGE_ORDER = ["Stage 1 (0-30 DPD)", "Stage 2 (31-90 DPD)", "Stage 3 (90+ DPD)"]


def _sf_header(page_title: str):
    import sfdata
    st.title(page_title)
    sfdata.ensure_fresh()
    if not sfdata.available():
        st.info(t("No Snowflake tables yet.") + " " +
                t("Ask the administrator to connect Snowflake: python bronze\\snowflake_sync.py --setup, then copy the tables."))
        st.stop()
    m = sfdata.meta()
    age = (pd.Timestamp.now() - pd.Timestamp(m.get("synced_at"))).total_seconds() / 60 if m.get("synced_at") else None
    st.caption(f"❄️ {t('Source')}: Snowflake {m.get('source', '').split('/')[-1]} · {m.get('tables', '')} · "
               f"{t('Last copy')}: {str(m.get('synced_at', '—'))[:16].replace('T', ' ')}"
               + (f" ({age:.0f} {t('min ago')})" if age is not None else "")
               + (f" · 🔄 {t('Updating from Snowflake…')}" if sfdata.refreshing() else ""))
    return sfdata


def _auc(score: pd.Series, bad: pd.Series) -> float:
    """Probability that a random good customer has a higher score than a random bad one (0.5 = no power)."""
    d = pd.DataFrame({"s": score, "b": bad}).dropna()
    nb, ng = int(d.b.sum()), int((1 - d.b).sum())
    if not nb or not ng:
        return float("nan")
    r = d.s.rank()
    return float((r[d.b == 0].sum() - ng * (ng + 1) / 2) / (ng * nb))


def portfolio():
    guard("portfolio")
    sf = _sf_header("🏦 " + t("Lending portfolio report"))
    sq = lambda sql: sf.sq(user(), sql)  # noqa: E731
    scope_note()
    as_of = sq("select max(due_date) filter (where status <> 'SCHEDULED') d from fct_installments "
               "where customer_id in {scope}").iloc[0]["d"]
    st.caption(f"📅 {t('Portfolio as of')} **{pd.Timestamp(as_of).date() if pd.notna(as_of) else '—'}** · "
               f"{t('balances include contractual interest; open = not closed')}")

    k = sq("""select count(*) loans, count_if(loan_status <> 'CLOSED') open_loans, sum(loan_amount) disbursed,
                     sum(current_balance) filter (where loan_status <> 'CLOSED') outstanding,
                     sum(current_balance) filter (where loan_status <> 'CLOSED' and dpd > 30) par30_bal,
                     sum(current_balance) filter (where loan_status <> 'CLOSED' and dpd > 90) npl_bal,
                     sum(loan_amount * interest_rate) / nullif(sum(loan_amount), 0) avg_rate,
                     avg((loan_status = 'DEFAULTED')::int) default_rate
              from fct_loans where customer_id in {scope}""").iloc[0]
    out = float(nz(k.outstanding))
    par30, npl = nz(k.par30_bal) / out if out else 0, nz(k.npl_bal) / out if out else 0
    pay = sq("""select sum(amount_paid) / nullif(sum(amount_due), 0) eff,
                       count_if(status = 'PAID') / nullif(count_if(status in ('PAID', 'PAID_LATE', 'OVERDUE')), 0) on_time
                from fct_installments where status <> 'SCHEDULED' and customer_id in {scope}""").iloc[0]
    rec = nz(sq("select sum(recovery_amount) / nullif(sum(amount_due), 0) r from fct_collections "
                "where customer_id in {scope}").iloc[0]["r"])
    kpi_cards([(t("Outstanding (EGP)"), money(out), "💼", "teal", f"{int(nz(k.open_loans)):,} {t('open loans')}"),
               (t("Disbursed (EGP)"), money(k.disbursed), "💸", "navy", f"{int(nz(k.loans)):,} {t('loans')}"),
               (t("NPL ratio (90+ DPD)"), f"{npl:.1%}", "🚨", "red", t("of outstanding balance")),
               (t("PAR 30"), f"{par30:.1%}", "⏰", "amber", t("of outstanding balance")),
               (t("Collection efficiency"), f"{nz(pay.eff):.1%}", "📥", "green", t("paid ÷ due, installments due so far")),
               (t("On-time payments"), f"{nz(pay.on_time):.1%}", "✅", "blue", t("of installments due")),
               (t("Recovery rate"), f"{rec:.1%}", "♻️", "purple", t("recovered ÷ due, collection actions")),
               (t("Average interest rate"), f"{nz(k.avg_rate):.1%}", "📈", "pink", t("weighted by amount"))])
    g1, g2, g3 = st.columns(3)
    with g1:
        st.plotly_chart(gauge(npl * 100, t("NPL ratio"), 40, [((0, 5), "#DCFCE7"), ((5, 10), "#FEF3C7"), ((10, 40), "#FECACA")]),
                        width="stretch")
    with g2:
        st.plotly_chart(gauge(par30 * 100, t("PAR 30"), 50, [((0, 8), "#DCFCE7"), ((8, 15), "#FEF3C7"), ((15, 50), "#FECACA")]),
                        width="stretch")
    with g3:
        st.plotly_chart(gauge(nz(pay.eff) * 100, t("Collection efficiency"), 100,
                              [((0, 85), "#FECACA"), ((85, 95), "#FEF3C7"), ((95, 100), "#DCFCE7")]), width="stretch")

    tabs = st.tabs([t("Portfolio quality"), t("Vintages"), t("Score validation"), t("Collections"),
                    t("Risk migration"), t("Limits & concentration"), t("Data quality")])

    # 1. portfolio quality: DPD buckets, IFRS 9 staging with an illustrative provision, products
    with tabs[0]:
        b = sq("""select case when dpd = 0 then 'Current' when dpd <= 30 then '1-30' when dpd <= 60 then '31-60'
                              when dpd <= 90 then '61-90' when dpd <= 180 then '91-180' else '180+' end dpd_bucket,
                         count(*) loans, sum(current_balance) balance
                  from fct_loans where loan_status <> 'CLOSED' and customer_id in {scope} group by 1""")
        c1, c2 = st.columns([3, 2])
        with c1:
            chart(px.bar(b, x="dpd_bucket", y="balance", color="dpd_bucket", color_discrete_map=BUCKET_COLORS,
                         category_orders={"dpd_bucket": BUCKETS}, title=t("Open balance by DPD bucket"),
                         labels=L("dpd_bucket", "balance")), 360)
        with c2:
            st.markdown("**" + t("IFRS 9 staging (illustrative provision)") + "**")
            r1, r2, r3 = st.columns(3)
            p1 = r1.number_input("Stage 1 %", 0.0, 100.0, 1.0, 0.5, key="pf_p1") / 100
            p2 = r2.number_input("Stage 2 %", 0.0, 100.0, 10.0, 1.0, key="pf_p2") / 100
            p3 = r3.number_input("Stage 3 %", 0.0, 100.0, 50.0, 5.0, key="pf_p3") / 100
            s = sq("""select case when dpd <= 30 then 'Stage 1 (0-30 DPD)' when dpd <= 90 then 'Stage 2 (31-90 DPD)'
                                  else 'Stage 3 (90+ DPD)' end stage, count(*) loans, sum(current_balance) balance
                      from fct_loans where loan_status <> 'CLOSED' and customer_id in {scope} group by 1""")
            s["share"] = s.balance / s.balance.sum() if len(s) else 0
            s["provision"] = s.apply(lambda r: r.balance * {STAGE_ORDER[0]: p1, STAGE_ORDER[1]: p2}.get(r.stage, p3), axis=1)
            s = s.set_index("stage").reindex(STAGE_ORDER).dropna(how="all").reset_index()
            table(s)
            cov = s.provision.sum() / s.balance.sum() if len(s) and s.balance.sum() else 0
            st.caption(f"{t('Total provision')}: **{money(s.provision.sum())} EGP** · {t('coverage')} {cov:.1%} · "
                       f"{t('rates are assumptions for discussion, not a calibrated ECL model')}")
        p = sq("""select product_type, count(*) loans, sum(loan_amount) disbursed,
                         sum(current_balance) filter (where loan_status <> 'CLOSED') outstanding,
                         sum(current_balance) filter (where loan_status <> 'CLOSED' and dpd > 30)
                           / nullif(sum(current_balance) filter (where loan_status <> 'CLOSED'), 0) par30_ratio,
                         sum(current_balance) filter (where loan_status <> 'CLOSED' and dpd > 90)
                           / nullif(sum(current_balance) filter (where loan_status <> 'CLOSED'), 0) npl_ratio,
                         avg((loan_status = 'DEFAULTED')::int) default_rate, avg(interest_rate) avg_interest_rate
                  from fct_loans where customer_id in {scope} group by 1 order by outstanding desc""")
        c3, c4 = st.columns(2)
        with c3:
            chart(px.bar(p, x="product_type", y=["par30_ratio", "npl_ratio"], barmode="group",
                         title=t("Risk by product (share of outstanding)"), labels=L("product_type", "value", "variable"),
                         color_discrete_sequence=[AMBER, RED]), 340)
        with c4:
            chart(px.pie(p, names="product_type", values="outstanding", hole=.55, title=t("Outstanding by product")), 340)
        table(p)
        download(p, "portfolio_by_product")

    # 2. vintages: loans grouped by disbursement quarter, share that ever went 30+ days late / defaulted
    with tabs[1]:
        v = sq("""with worst as (select loan_id, max(days_late) worst_late from fct_installments
                                 where customer_id in {scope} group by 1)
                  select date_trunc('quarter', disbursement_date) vintage, product_type, count(*) loans,
                         avg((l.dpd > 30 or coalesce(w.worst_late, 0) > 30)::int) ever_30_rate,
                         avg((loan_status = 'DEFAULTED')::int) default_rate
                  from fct_loans l left join worst w using (loan_id)
                  where l.customer_id in {scope} group by 1, 2 order by 1""")
        tot = v.assign(e=v.ever_30_rate * v.loans, d=v.default_rate * v.loans).groupby("vintage", as_index=False) \
               .agg(loans=("loans", "sum"), e=("e", "sum"), d=("d", "sum"))
        tot["ever_30_rate"], tot["default_rate"] = tot.e / tot.loans, tot.d / tot.loans
        fig = go.Figure([go.Bar(x=tot.vintage, y=tot.loans, name=cols("loans"), marker_color="#CBD5E1", yaxis="y2"),
                         go.Scatter(x=tot.vintage, y=tot.ever_30_rate, name=cols("ever_30_rate"), line=dict(color=AMBER, width=3)),
                         go.Scatter(x=tot.vintage, y=tot.default_rate, name=cols("default_rate"), line=dict(color=RED, width=3))])
        fig.update_layout(title=t("Vintage curve: quality of each disbursement quarter"), yaxis=dict(tickformat=".0%"),
                          yaxis2=dict(overlaying="y", side="right", showgrid=False))
        chart(fig, 380)
        st.caption(t("Recent quarters look better partly because their loans have had less time to go bad (immature vintages)."))
        chart(px.line(v, x="vintage", y="default_rate", color="product_type", markers=True,
                      title=t("Default rate by vintage and product"), labels=L("vintage", "default_rate", "product_type")), 340)
        download(v, "vintages")

    # 3. score validation: does the credit score / risk band at disbursement separate good from bad loans?
    with tabs[2]:
        s = sq("""select l.loan_id, l.loan_status, l.dpd, d.credit_score, d.risk_band
                  from fct_loans l left join dim_customers d using (customer_sk)
                  where l.customer_id in {scope} and (l.loan_status <> 'ACTIVE' or l.dpd > 0)""")
        s["bad"] = (s.loan_status == "DEFAULTED").astype(int)
        auc = _auc(s.credit_score, s.bad)
        gini = 2 * auc - 1 if auc == auc else float("nan")
        band = s.groupby("risk_band", as_index=False).agg(loans=("loan_id", "count"), default_rate=("bad", "mean"))
        s["score_band"] = (s.credit_score // 50 * 50).astype("Int64").astype(str) + "+"
        sb = s.groupby("score_band", as_index=False).agg(loans=("loan_id", "count"), default_rate=("bad", "mean"))
        kpi_cards([(t("AUC of the credit score"), f"{auc:.2f}", "🎯", "blue", t("0.50 = no better than chance · 0.70+ = useful")),
                   (t("Gini"), f"{gini:.2f}", "📐", "purple", t("2 × AUC − 1")),
                   (t("Default rate HIGH band"), f"{band.set_index('risk_band').default_rate.get('HIGH', float('nan')):.1%}", "🔴", "red"),
                   (t("Default rate LOW band"), f"{band.set_index('risk_band').default_rate.get('LOW', float('nan')):.1%}", "🟢", "green")])
        c1, c2 = st.columns(2)
        with c1:
            chart(px.bar(band, x="risk_band", y="default_rate", color="risk_band", color_discrete_map=BAND_COLORS,
                         category_orders={"risk_band": BAND_ORDER}, title=t("Default rate by risk band at disbursement"),
                         labels=L("risk_band", "default_rate")), 340)
        with c2:
            chart(px.bar(sb[sb.loans >= 30], x="score_band", y="default_rate", color_discrete_sequence=[NAVY],
                         title=t("Default rate by credit score (bands with 30+ loans)"), labels=L("score_band", "default_rate")), 340)
        if auc == auc and auc < 0.6:
            st.warning(t("Finding: the credit score does not separate defaulters from good payers (AUC close to 0.5). "
                         "Defaults in this data do not depend on the score, so approving or pricing by risk band would not "
                         "reduce losses. Recommendation: recalibrate the scorecard on repayment history before using it."))
        st.caption(t("Loans that had a chance to show their outcome: closed, defaulted, or with days past due."))

    # 4. collections: which channel recovers, at which delinquency stage
    with tabs[3]:
        ch = sq("""select channel, count(*) actions, sum(amount_due) amount_due, sum(recovery_amount) recovered,
                          sum(recovery_amount) / nullif(sum(amount_due), 0) recovery_rate,
                          avg(has_recovery::int) success_rate, avg(dpd_at_action) avg_dpd
                   from fct_collections where customer_id in {scope} group by 1 order by recovered desc""")
        c1, c2 = st.columns(2)
        with c1:
            chart(px.bar(ch, x="channel", y="recovery_rate", color="channel", title=t("Recovery rate by channel"),
                         labels=L("channel", "recovery_rate")), 340)
        with c2:
            bk = sq("""select dpd_bucket, count(*) actions, sum(recovery_amount) / nullif(sum(amount_due), 0) recovery_rate
                       from fct_collections where customer_id in {scope} group by 1""")
            chart(px.bar(bk, x="dpd_bucket", y="recovery_rate", color="dpd_bucket", color_discrete_map={**BUCKET_COLORS, "90+": RED},
                         category_orders={"dpd_bucket": ["1-30", "31-60", "61-90", "90+"]},
                         title=t("Recovery rate by days past due at the action"), labels=L("dpd_bucket", "recovery_rate")), 340)
        table(ch)
        o = sq("""select date_trunc('month', collection_date) as month, outcome, count(*) actions from fct_collections
                  where customer_id in {scope} group by 1, 2 order by 1""")
        chart(px.area(o, x="month", y="actions", color="outcome", title=t("Collection outcomes per month"),
                      labels=L("month", "actions", "outcome")), 340)
        st.caption(t("Early action pays: recovery falls sharply once an installment is more than 30 days late."))
        download(ch, "collections_by_channel")

    # 5. risk migration between consecutive customer versions (SCD2 history in dim_customers)
    with tabs[4]:
        m = sq("""with v as (select customer_id, risk_band,
                                    lag(risk_band) over (partition by customer_id order by valid_from) prev_band
                             from dim_customers where customer_id in {scope})
                  select prev_band from_band, risk_band to_band, count(*) changes from v where prev_band is not null
                  group by 1, 2""")
        if m.empty:
            st.info(t("No history yet."))
        else:
            mat = m.pivot_table(index="from_band", columns="to_band", values="changes", aggfunc="sum", fill_value=0) \
                   .reindex(index=BAND_ORDER, columns=BAND_ORDER, fill_value=0)
            pct = mat.div(mat.sum(axis=1), axis=0)
            rank = {b: i for i, b in enumerate(BAND_ORDER)}
            down = int(m[m.apply(lambda r: rank[r.to_band] > rank[r.from_band], axis=1)].changes.sum())
            up = int(m[m.apply(lambda r: rank[r.to_band] < rank[r.from_band], axis=1)].changes.sum())
            kpi_cards([(t("Downgrades"), f"{down:,}", "📉", "red", t("to a riskier band")),
                       (t("Upgrades"), f"{up:,}", "📈", "green", t("to a safer band")),
                       (t("Net migration"), f"{down - up:+,}", "⚖️", "amber" if down > up else "teal",
                        t("positive = portfolio getting riskier")), (t("Customer versions"), f"{int(m.changes.sum()):,}", "🗂️", "navy")])
            fig = px.imshow(pct, text_auto=".0%", color_continuous_scale="Blues", aspect="auto",
                            labels=dict(x=cols("to_band"), y=cols("from_band"), color="%"),
                            title=t("Risk band migration matrix (row = from, column = to)"))
            chart(fig, 380)
            cur = sq("select risk_band, count(*) customers from dim_customers where is_current and customer_id in {scope} group by 1")
            chart(px.pie(cur, names="risk_band", values="customers", hole=.55, color="risk_band", color_discrete_map=BAND_COLORS,
                         title=t("Customers by current risk band")), 320)

    # 6. limits and concentration
    with tabs[5]:
        u = sq("""with lim as (select customer_id, credit_limit from stg_credit_limits
                               qualify row_number() over (partition by customer_id order by effective_date desc, limit_id desc) = 1),
                       bal as (select customer_id, sum(loan_amount - principal_paid_amount) principal
                               from fct_loans where loan_status <> 'CLOSED' and customer_id in {scope} group by 1)
                  select customer_id, principal, credit_limit, principal / nullif(credit_limit, 0) utilisation
                  from bal join lim using (customer_id)""")
        if len(u):
            u["band"] = pd.cut(u.utilisation, [-1, .25, .5, .75, 1.0, float("inf")],
                               labels=["0-25%", "25-50%", "50-75%", "75-100%", "> 100%"])
            ub = u.groupby("band", observed=False, as_index=False).agg(customers=("customer_id", "count"))
            over = int((u.utilisation > 1).sum())
            kpi_cards([(t("Customers with open loans"), f"{len(u):,}", "👥", "blue"),
                       (t("Median limit utilisation"), f"{u.utilisation.median():.0%}", "📊", "teal", t("open principal ÷ current limit")),
                       (t("Above their limit"), f"{over:,}", "⛔", "red", f"{over / len(u):.0%} {t('of customers')}")])
            chart(px.bar(ub, x="band", y="customers", color="band",
                         color_discrete_sequence=[GREEN, TEAL, BLUE, AMBER, RED],
                         title=t("Limit utilisation"), labels=L("band", "customers")), 320)
            if over:
                st.warning(t("Customers above their credit limit come from older batches, generated before the limit "
                             "check was added to the source (fixed 2026-12-07): exposure control would flag them."))
        cc = sq("""select d.city, d.segment, sum(l.current_balance) outstanding,
                          sum(l.current_balance) filter (where l.dpd > 90) npl_balance
                   from fct_loans l join dim_customers d on d.customer_id = l.customer_id and d.is_current
                   where l.loan_status <> 'CLOSED' and l.customer_id in {scope} group by 1, 2""")
        city = cc.groupby("city", as_index=False)[["outstanding", "npl_balance"]].sum().sort_values("outstanding", ascending=False)
        city["share"] = city.outstanding / city.outstanding.sum() if len(city) else 0
        city["npl_ratio"] = city.npl_balance / city.outstanding
        hhi = float((city.share ** 2).sum()) if len(city) else 0
        top3 = float(city.share.head(3).sum()) if len(city) else 0
        st.caption(f"{t('Top 3 governorates hold')} **{top3:.0%}** {t('of outstanding')} · HHI {hhi:.3f} "
                   f"({t('below 0.15 = not concentrated')})")
        c1, c2 = st.columns(2)
        with c1:
            chart(px.bar(city.head(10).iloc[::-1], y="city", x="outstanding", orientation="h", color="npl_ratio",
                         color_continuous_scale="Reds", title=t("Top 10 governorates by outstanding"),
                         labels=L("city", "outstanding", "npl_ratio")), 400)
        with c2:
            chart(px.treemap(cc, path=["segment", "city"], values="outstanding", color="segment",
                             title=t("Outstanding: segment → governorate")), 400)
        table(city)
        download(city, "concentration_by_governorate")

    # 7. data quality of the Snowflake data (live checks + what was fixed at the source)
    with tabs[6]:
        dq = sq("""select
              (select count(*) from fct_collections where customer_id in {scope}) collections,
              (select count(*) from fct_collections c join fct_installments i using (installment_sk)
                 where c.customer_id in {scope} and i.loan_id = c.loan_id) collections_linked,
              (select count(*) from fct_loans l join dim_customers d on d.customer_id = l.customer_id and d.is_current
                 where l.customer_id in {scope} and l.disbursement_date < d.onboarding_date) loans_before_onboarding,
              (select count(*) from fct_loans where customer_id in {scope}) loans,
              (select count(*) - count(distinct national_id) from dim_customers where is_current and customer_id in {scope}) dup_national_ids,
              (select count(*) from (select customer_id from dim_customers where customer_id in {scope} and is_current
                                     group by 1 having count(*) > 1)) customers_with_2_current""").iloc[0]
        kpi_cards([(t("Collections linked to their loan"), f"{dq.collections_linked / max(dq.collections, 1):.1%}", "🔗",
                    "green", f"{int(dq.collections_linked):,} / {int(dq.collections):,}"),
                   (t("Loans before onboarding"), f"{int(dq.loans_before_onboarding):,}", "📆", "amber",
                    f"{dq.loans_before_onboarding / max(dq.loans, 1):.0%} {t('of loans, older batches')}"),
                   (t("Duplicate national IDs"), f"{int(dq.dup_national_ids):,}", "🪪", "red", t("older batches")),
                   (t("Customers with 2 current versions"), f"{int(dq.customers_with_2_current):,}", "🗂️", "teal")])
        st.markdown(t("**Found and fixed at the source on 2026-12-07** (generator, loader and dbt):") + "\n\n- "
                    + "\n- ".join([t("Collections: LOAN_ID and INSTALLMENT_ID were swapped by a positional COPY — 39,600 rows repaired, loader now names its columns."),
                                   t("Silver / Gold had stopped refreshing on 2026-12-04 — rebuilt; the loader now reports a failed rebuild."),
                                   t("dim_customers kept no history — rebuilt as SCD Type 2 from the dated updates."),
                                   t("New batches: loans start after onboarding and within the credit limit, unique national IDs, one update per day.")]))
        st.caption(t("The remaining counts above come from the first load and older batches; new data passes every rule."))


# ─────────────────────────── 10. Snowflake ───────────────────────────
# Shady 2026-12-07: the tables the team built in Snowflake, shown next to our own data. bronze/snowflake_sync.py copies
# them (Gold + the limits table) into warehouse/snowflake.duckdb and the copy refreshes itself (sfdata). Their columns
# are not ours, so a role without full personal data never sees a column whose name looks personal.
PERSONAL = ("name", "phone", "mobile", "email", "mail", "national", "ssn", "passport", "address", "birth", "iban", "card_number")


def _personal(col: str) -> bool:
    c = col.lower()
    return any(w in c for w in PERSONAL)


def snowflake():
    guard("snowflake")
    sf = _sf_header("❄️ " + t("Snowflake data"))
    tabs = sf.raw("""select table_name, estimated_size rows, column_count from duckdb_tables()
                     where table_name <> '_meta' order by table_name""")
    log = ROOT / "lake" / "_audit" / "snowflake_sync_log.csv"
    last = pd.read_csv(log) if log.exists() else pd.DataFrame()
    kpi_cards([(t("Snowflake tables"), len(tabs), "❄️", "blue"),
               (t("Rows"), f"{int(tabs['rows'].sum()):,}", "🧮", "teal"),
               (t("Last copy"), str(sf.meta().get("synced_at", "—"))[:16].replace("T", " "), "🕒", "green")])
    if user().can_run("snowflake") and st.button("🔄 " + t("Copy from Snowflake now")):
        import ops
        with st.spinner(t("Running…")):
            try:
                ok, _ = ops.run_job("snowflake", user().username)
            except RuntimeError:
                ok = False
        st.cache_data.clear()
        (st.success if ok else st.error)(t("Finished") if ok else t("Failed"))
    name = st.selectbox(t("Table"), tabs["table_name"].tolist())
    if name not in set(tabs["table_name"]):
        st.stop()
    ident = '"' + name.replace('"', '') + '"'
    all_cols = [c for c in sf.raw(f"describe {ident}")["column_name"]]
    hidden = [c for c in all_cols if _personal(c)] if user().pii != "full" else []
    shown = [c for c in all_cols if c not in hidden]
    sel = ", ".join('"' + c.replace('"', '') + '"' for c in shown) or "1"
    df = sf.raw(f"select {sel} from {ident} limit 1000")
    n = int(sf.raw(f"select count(*) n from {ident}").iloc[0]["n"])
    st.caption(f"{t('Rows')}: {n:,} · {t('Columns')}: {len(all_cols)}"
               + (f" · {t('Hidden for your role (personal data)')}: {', '.join(hidden)}" if hidden else ""))

    st.subheader(t("Preview"))
    table(df, height=360)
    download(df, f"snowflake_{name}")

    prof = []
    for c in shown:
        s_ = df[c]
        prof.append({"column": c, "type": str(s_.dtype), "nulls": int(s_.isna().sum()), "distinct": int(s_.nunique())})
    st.subheader(t("Column profile"))
    table(pd.DataFrame(prof))

    cats = [c for c in shown if (df[c].dtype == object or pd.api.types.is_string_dtype(df[c]))
            and 1 < df[c].nunique() <= 30]
    nums = [c for c in shown if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
            and not c.lower().endswith("id")]
    dates = [c for c in shown if pd.api.types.is_datetime64_any_dtype(df[c])
             or (len(df) and df[c].dtype == object and df[c].dropna().map(lambda x: hasattr(x, "year")).all())]
    if cats:
        c = cats[0]
        top = sf.raw(f'select "{c}" v, count(*) n from {ident} group by 1 order by 2 desc limit 15')
        st.subheader(f"{t('Top values')} — {c}")
        chart(px.bar(top, x="n", y="v", orientation="h", color_discrete_sequence=[TEAL], labels={"n": t("Rows"), "v": c}), 380)
    if dates and nums:
        d, m = dates[0], nums[0]
        ts = sf.raw(f'select date_trunc(\'month\', "{d}") period, sum("{m}") total from {ident} group by 1 order by 1')
        st.subheader(f"{t('Over time')} — {m}")
        chart(px.line(ts, x="period", y="total", markers=True, color_discrete_sequence=[BLUE],
                      labels={"period": d, "total": m}), 320)
    if not last.empty:
        st.subheader(t("Last copies"))
        table(last.tail(12).iloc[::-1])


# ─────────────────────────── 12. Data layers (Bronze / Silver / Gold) ───────────────────────────
# Shady 2026-12-09: each team role reads the tables of its layers straight from the warehouse. Same rules as every
# page: customer rows only inside the role's scope ({scope}), personal columns hidden or names masked by the role's
# pii level, table names only from the warehouse catalogue (never typed), the security schema never listed.
LAYERS = ("bronze", "silver", "gold")


def layers():
    guard("layers")
    st.title("🗂️ " + t("Data layers"))
    st.caption(t("Read the warehouse tables of each layer. Customer rows follow your role's scope; personal columns follow your role's name rule."))
    allowed = [s for s in LAYERS if s in user().layers]
    layer = st.radio(t("Layer"), allowed, horizontal=True, format_func=lambda s: s.capitalize())
    cat = q(user(), "select table_name, column_name from information_schema.columns where table_schema = ? "
                    "order by table_name, ordinal_position", (layer,), unscoped=True)
    tabs = sorted(cat["table_name"].unique())
    if not tabs:
        st.info(t("No tables in this layer."))
        st.stop()
    name = st.selectbox(t("Table"), tabs)
    if name not in tabs:
        st.stop()
    cols = cat.loc[cat["table_name"] == name, "column_name"].tolist()
    rel = f'{layer}."{name}"'
    if "customer_id" in cols:
        where = "where customer_id in {scope}"
    elif "segment" in cols and "*" not in user().segments:
        where = "where segment in (" + ", ".join("'" + s.replace("'", "''") + "'" for s in user().segments) + ")"
    elif "*" in user().segments and "*" in user().cities:
        where = ""
    else:
        st.warning(t("This table has no customer key, so it is only shown to roles that see every customer."))
        st.stop()
    cid = safe_customer_id(st.text_input(t("Customer ID (optional)"), "")) if "customer_id" in cols else None
    if cid:
        where += f" and customer_id = '{cid}'"
    try:
        n = q(user(), f"select count(*) n from {rel} {where}", unscoped=not where)["n"].iloc[0]
        df = q(user(), f"select * from {rel} {where} limit 500", unscoped=not where)
    except PermissionError:
        st.warning(t("This table has no customer key, so it is only shown to roles that see every customer."))
        st.stop()
    df = apply_pii(user(), df)
    hidden = [c for c in df.columns if _personal(c) and not (c == "full_name" and user().pii == "masked")]
    if user().pii != "full" and hidden:
        df = df.drop(columns=hidden)
        st.caption(t("Hidden for your role:") + " " + ", ".join(hidden))
    kpi_cards([(t("Rows"), f"{int(n):,}", "🧮", "blue"), (t("Columns"), len(df.columns), "📋", "teal")])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if user().export:
        download(df, f"{layer}_{name}")


PAGES = {
    "executive": ("Executive overview", "📊", executive),
    "customer360": ("Customer 360", "👤", customer360),
    "lending": ("Lending / Credit", "💳", lending),
    "collections": ("Collections", "📞", collections),
    "risk": ("Risk", "⚠️", risk),
    "retail": ("Retail & payments", "🏦", retail),
    "data_quality": ("Data quality", "🧪", data_quality),
    "admin": ("Users & permissions", "🔐", admin),
    "operations": ("Operations", "⚙️", operations),
    "snowflake": ("Snowflake data", "❄️", snowflake),
    "portfolio": ("Lending portfolio report", "🏦", portfolio),
    "layers": ("Data layers", "🗂️", layers),
}
