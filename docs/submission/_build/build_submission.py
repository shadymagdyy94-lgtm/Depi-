# Builds the DEPI submission documents 02-04 (HTML -> PDF with Edge headless).
# Usage: python docs/submission/_build/build_submission.py
import pathlib, subprocess

HERE = pathlib.Path(__file__).parent
OUT = HERE.parent
ASSETS = (OUT / "assets").as_uri()
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
DATE = "10 December 2026"
TEAM = ("Shrief Magdy Mohamed (Team Leader) · Ahmed Hany Ramdan · Mohamed Ahmed Moussa · "
        "Ahmed Saber Abd Elghany · Mennatullah Tarek Mahmoud · Abd Elrahman Ahmed Ismaail")

CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10.5pt; color: #14213D; line-height: 1.45; }
.band { background: #0F2A44; color: #fff; padding: 16px 20px; border-radius: 8px; margin-bottom: 14px; }
.band .eb { font-size: 8.5pt; letter-spacing: 2px; color: #9FB6CC; text-transform: uppercase; }
.band h1 { margin: 4px 0 2px; font-size: 21pt; }
.band p { margin: 2px 0 0; color: #F2A93B; font-size: 10pt; }
h2 { font-size: 13.5pt; color: #0F2A44; border-bottom: 2px solid #F2A93B; padding-bottom: 3px; margin: 18px 0 8px; page-break-after: avoid; }
h3 { font-size: 11pt; color: #12807A; margin: 12px 0 4px; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px; font-size: 9.2pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th { background: #0F2A44; color: #fff; text-align: left; padding: 5px 6px; }
td { border-bottom: 1px solid #E4EAF0; padding: 4px 6px; vertical-align: top; }
tr:nth-child(even) td { background: #F7F8F5; }
code { font-family: Consolas, monospace; font-size: 8.8pt; background: #EEF2F6; padding: 0 3px; border-radius: 3px; }
.box { background: #F3F8F5; border-left: 4px solid #12807A; padding: 8px 12px; border-radius: 4px; margin: 8px 0; }
.small { font-size: 8.5pt; color: #5B6B7A; }
img.shot { width: 100%; border: 1px solid #DDD6C8; border-radius: 6px; margin: 4px 0 2px; }
.cap { font-size: 8.5pt; color: #5B6B7A; margin-bottom: 10px; }
.grid2 { display: flex; gap: 10px; page-break-inside: avoid; } table.keep { page-break-inside: avoid; } .grid2 > div { flex: 1; }
.pb { page-break-before: always; }
ul { margin: 4px 0 8px; padding-left: 20px; } li { margin: 2px 0; }
"""


def page(title, subtitle, body):
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>
<div class="band"><div class="eb">DEPI · Data Engineering · Group A · FinTech Customer 360 Lakehouse</div>
<h1>{title}</h1><p>{subtitle}</p></div>
<p class="small">Team: {TEAM}<br>Repository: github.com/shadymagdyy94-lgtm/Depi- · Version 1.0 · {DATE}</p>
{body}
</body></html>"""


def tbl(head, rows, keep=False):
    h = "".join(f"<th>{x}</th>" for x in head)
    r = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table{' class=keep' if keep else ''}><tr>{h}</tr>{r}</table>"


# ---------------------------------------------------------------- 02 Stakeholder Analysis
stake = page("Stakeholder Analysis", "Who the platform serves, what each group needs, and how we involved them", f"""
<h2>1. Purpose and scope</h2>
<p>The FinTech Customer 360 Lakehouse gives a consumer-lending business one trusted, historical view of every customer:
loans, installments, collections, credit limits and risk. This document lists the people and groups who are affected by the
platform or can affect it, what each one needs from it, and how the project met those needs.</p>

<h2>2. Stakeholder register</h2>
{tbl(["Stakeholder", "Role / interest", "What they need from the platform", "What we delivered"], [
 ["<b>Executive management</b>", "Sponsor; decides on lending policy and budget", "Portfolio size, NPL, default and recovery rates at a glance; trend over time", "Executive overview page (app) and Executive page (Power BI); read-only role with names masked"],
 ["<b>Risk management</b>", "Owns credit risk and provisioning", "Risk-band distribution and migration, score quality, point-in-time history (SCD2)", "Risk page, <code>mart_risk_migration</code>, as-of date in Power BI, score validation and IFRS 9 tab in the portfolio report"],
 ["<b>Lending / credit</b>", "Approves and monitors loans", "Loan performance by product, segment and vintage; limits and utilisation", "Lending page, <code>mart_loan_performance</code>, limits and concentration (HHI) tab"],
 ["<b>Collections</b>", "Recovers overdue amounts", "Who is overdue, by DPD bucket; which actions recover money", "Collections page, <code>mart_collections</code>, recovery by bucket and action; agents see only their segment (row-level security)"],
 ["<b>Customer service</b>", "Answers customer questions", "One screen per customer: loans, limits, history", "Customer 360 page by customer ID; no export"],
 ["<b>Retail banking & payments</b>", "Accounts, cards, transactions", "Product holding and activity", "Retail page and contract ready; data not yet in the Snowflake source (loads empty)"],
 ["<b>Data & IT team</b>", "Runs and supports the platform", "Reliable daily loads, tests, freshness alerts, audit trail", "Airflow DAG (12 tasks), 5-minute Snowflake auto-sync, data-quality page, operations jobs per role, audit log"],
 ["<b>Compliance / data protection</b>", "Protects personal data", "Least-privilege access; personal data hidden unless needed", "Role-based pages, RLS by segment and city, names full / masked / hidden per role, hashed passwords, lockout, admin audit"],
 ["<b>Source data owner</b> (Snowflake)", "Generates the raw data hourly (Abd Elrahman)", "A clear contract; quick feedback on bad data", "Extract with row-count reconciliation; quarantine tables with the reason for every rejected row"],
 ["<b>DEPI instructors and evaluators</b>", "Assess the graduation project", "A working end-to-end system, documentation, a clear demo", "Architecture document v1.8 (EN + AR), demo deck, this submission package, live demo"],
 ["<b>Project team</b> (6 members)", "Build and present the platform", "Clear ownership, shared repository, working setup on each PC", "One task sheet per member, <code>SETUP_NEW_PC.bat</code>, GitHub repository, team roles in the app"],
])}

<h2>3. Power / interest grid</h2>
{tbl(["", "Low interest", "High interest"], [
 ["<b>High power</b>", "Compliance / data protection: <i>keep satisfied</i> (privacy rules built in, not added later)", "Executive management, Risk management, DEPI evaluators: <i>manage closely</i> (KPIs agreed in the plan, demo rehearsed)"],
 ["<b>Low power</b>", "Retail banking (data not yet available): <i>monitor</i>", "Lending, Collections, Customer service, Data & IT, Source data owner: <i>keep informed</i> (pages built per role, feedback through the team)"],
])}

<h2>4. Requirements traced to stakeholders</h2>
{tbl(["Requirement (project plan)", "Main stakeholder", "Where it is met", "Evidence"], [
 ["Track full customer history", "Risk", "Silver <code>dim_customer_history</code> (dbt snapshot, SCD Type 2)", "Exactly one current version per customer; no gaps (dbt test)"],
 ["Point-in-time reporting", "Risk, Executive", "As-of date in Power BI; facts linked to the version valid at that time", "Demo step 5"],
 ["Customer 360 view", "Customer service, Executive", "Gold <code>mart_customer360</code>; app and Power BI pages", "One row per customer, reconciled to Silver"],
 ["Loan performance analytics", "Lending", "Gold <code>mart_loan_performance</code>", "Gold-to-Silver reconciliation test"],
 ["Collections analytics", "Collections", "Gold <code>mart_collections</code>", "Recovery rate by bucket and action"],
 ["Risk migration tracking", "Risk", "Gold <code>mart_risk_migration</code>", "Every band change with direction and steps"],
 ["Credit limit history", "Lending, Risk", "Silver <code>dim_limit_history</code>", "Valid-from / valid-to per limit type"],
])}

<h2>5. Communication plan</h2>
{tbl(["Audience", "What", "Channel", "When"], [
 ["Team", "Task sheets, pull-request reviews, run sheet", "GitHub, group chat, task PDFs", "Daily during the build; rehearsal before the demo"],
 ["Source data owner", "Data issues found by tests (e.g. loans before onboarding, duplicate IDs)", "Direct message with the failing query", "As soon as a test fails"],
 ["Business users", "Dashboards and the departments app", "App with login, Power BI", "Data refreshed within 5 minutes of a new Snowflake batch"],
 ["Evaluators", "Architecture document, deck, demo, this package", "GitHub + presentation", "Final demo, 10 Dec 2026"],
])}

<h2>6. Risks from a stakeholder view</h2>
{tbl(["Risk", "Affected", "Mitigation"], [
 ["Source data arrives late or incomplete", "All users", "Freshness check warns after 24 h and stops after 26 h; nothing loads without <code>_SUCCESS</code> and matching row counts"],
 ["Wrong numbers reach management", "Executive, Risk", "111 dbt data tests and Gold-to-Silver reconciliation; a new copy goes live only if every test passes"],
 ["Personal data seen by the wrong person", "Customers, Compliance", "Role pages, server-side row-level security, masking, audit log"],
 ["Cloud cost", "Executive", "Synapse dedicated pool resumed only for the run and paused after it; budget alert at USD 200"],
])}
""")

# ---------------------------------------------------------------- 03 Database Design
db = page("Database Design", "Source contract, medallion layers, star schema with SCD Type 2, and Gold marts", f"""
<h2>1. Design overview</h2>
<p>The data flows through a <b>medallion</b> design. <b>Bronze</b> keeps every delivery as received (immutable, partitioned
by extract date). <b>Silver</b> cleans and types the data, quarantines bad rows, keeps customer history as <b>SCD Type 2</b>,
and holds a <b>star schema</b> (dimensions + facts). <b>Gold</b> holds six business marts at a fixed grain.
Source: Snowflake <code>FINTECH_DB.BRONZE</code>. Local engine: DuckDB; cloud target: ADLS Gen2 (Bronze files) + Azure
Synapse dedicated SQL pool (Silver/Gold). All transformations are dbt models.</p>
<div class="box">Row counts below are from the warehouse on {DATE} (as-of date of the data: 31 Dec 2025). The source grows every hour,
so the counts are a snapshot.</div>

<h2>2. Source contract and Bronze</h2>
<p>Every Bronze table carries four audit columns: <code>ingestion_time</code>, <code>source_file</code>, <code>batch_id</code>,
<code>extract_date</code>. A file is loaded only after the extract writes <code>_SUCCESS</code> and its row count matches Snowflake;
each file gets a SHA-256 fingerprint in <code>lake/_audit/bronze_load_log.csv</code>. A newer delivery for the same date supersedes
the older one, which is kept.</p>
{tbl(["Bronze table", "Rows", "Business key", "Main columns"], [
 ["customers", "7,350", "customer_id", "full_name, gender, birth_date, national_id, city, segment, credit_score, risk_band, join_date, kyc_status"],
 ["customer_snapshots", "21,957", "customer_id + snapshot_date", "credit_score, risk_band, segment (dated changes: the history source)"],
 ["loans", "36,750", "loan_id → customer_id", "product_type, loan_amount_egp, interest_rate, tenor_months, disbursement/maturity/closed dates, outstanding_balance, dpd, loan_status"],
 ["installments", "252,174", "installment_id → loan_id", "installment_no, due_date, amount_due, paid_date, amount_paid, days_past_due, status"],
 ["collections", "44,100", "collection_id → loan_id, customer_id", "collection_date, dpd_at_action, bucket, action, amount_due, recovered_amount, agent_id"],
 ["limits", "14,700", "limit_id → customer_id", "credit_limit_egp, limit_type, change_reason, effective_date"],
 ["accounts / cards / transactions", "0", "account_id / card_id / transaction_id", "In the contract, not yet in Snowflake: they load empty and the models handle it"],
])}

<h2>3. Silver: staging and quarantine</h2>
<p>One <code>stg_*</code> model per source table: types cast, names standardised, read from the latest extract only (a newer delivery replaces an older one).
Rows that break a rule go to a <code>__rejected</code> table with the reason instead of stopping the run:</p>
{tbl(["Quarantine table", "Example rules"], [
 ["stg_customers__rejected", "customer_id is null; risk_band not LOW / MEDIUM / HIGH; credit_score outside 300-850"],
 ["stg_loans__rejected", "loan_id or customer_id is null; loan_amount_egp &lt;= 0; dpd &lt; 0; customer rejected or unknown (cascade)"],
 ["stg_installments__rejected", "installment_id or loan_id is null; negative amount; loan rejected or unknown"],
 ["stg_collections__rejected", "collection_id or loan_id is null; dpd_at_action &lt; 0; negative amount; loan rejected or unknown"],
])}

<h2>4. Silver: star schema</h2>
{tbl(["Table", "Type", "Grain", "Keys", "Rows"], [
 ["dim_customer_history", "Dimension, SCD Type 2", "one row per customer version", "PK customer_sk; customer_id; valid_from / valid_to; is_current; version_no", "28,360 (7,350 current)"],
 ["dim_limit_history", "Dimension, SCD Type 2", "one row per customer, limit type and validity period", "PK limit_sk; customer_id; valid_from / valid_to; is_current", "14,689"],
 ["dim_date", "Dimension", "one row per calendar day", "PK date_sk (yyyymmdd)", "9,496"],
 ["fct_loans", "Fact", "one row per loan", "PK loan_id; FK customer_sk, disbursement/maturity/closed date_sk", "36,750"],
 ["fct_installments", "Fact", "one row per installment", "PK installment_id; FK loan_id, customer_sk, due/paid date_sk", "252,174"],
 ["fct_collections", "Fact", "one row per collection action", "PK collection_id; FK loan_id, customer_sk, collection_date_sk", "44,100"],
])}
<h3>How SCD Type 2 works here</h3>
<ul>
<li>A dbt <b>snapshot</b> (<code>customer_history_snapshot</code>) tracks risk_band, credit_score, segment and city. Each change closes the old row
(<code>valid_to</code>) and opens a new one; exactly one row per customer has <code>is_current = 1</code>.</li>
<li>Dated updates from <code>customer_snapshots</code> are back-filled so history starts at the real change date, not the load date.</li>
<li>Every fact row gets the <code>customer_sk</code> of the version that was valid on the event date, so a report "as of" any past date is correct.</li>
<li>Tests: one current version per customer, no gaps or overlaps (<code>assert_customer_history_contiguous</code>), unique keys, foreign keys resolve.</li>
</ul>

<h2>5. Gold: business marts</h2>
{tbl(["Mart", "Grain", "Answers", "Rows"], [
 ["mart_customer360", "one row per customer (current)", "exposure, overdue, max DPD, limit utilisation, defaults, number of risk changes", "7,350"],
 ["mart_loan_performance", "cohort month × product × segment", "disbursed, open and NPL balance, default rate, on-time rate", "936"],
 ["mart_collections", "week × DPD bucket × action × segment", "actions, amount due, recovered, recovery rate", "5,337"],
 ["mart_risk_migration", "one row per risk-band change", "from → to, direction, steps, direct jumps", "5,241"],
 ["mart_portfolio_snapshot", "date × segment × product × bucket", "installments and loans in arrears, arrears amount", "4,146"],
 ["mart_risk_band_trend", "date × risk band × segment", "customers and average score per band over time", "718"],
])}
<p>Gold reconciles to Silver by tests (<code>assert_gold_customer360_reconciles</code>, <code>assert_gold_loans_collections_reconcile</code>,
<code>assert_gold_portfolio_snapshot_reconciles</code>, <code>assert_gold_risk_band_trend_reconciles</code>). In total the build runs
<b>138 dbt steps</b> with <b>111 data tests</b>.</p>

<h2>6. Entity relationships</h2>
<svg viewBox="0 0 720 250" width="100%" aria-label="Star schema">
<style>.b{{fill:#fff;stroke:#0F2A44;stroke-width:1.5}} .d{{fill:#E8F4F2;stroke:#12807A;stroke-width:1.5}} text{{font-family:Segoe UI;font-size:11px;fill:#14213D}} .t{{font-weight:700}} line{{stroke:#5B6B7A;stroke-width:1.2}}</style>
<line x1="360" y1="125" x2="130" y2="45"/><line x1="360" y1="125" x2="590" y2="45"/><line x1="360" y1="125" x2="130" y2="205"/><line x1="360" y1="125" x2="590" y2="205"/>
<line x1="590" y1="45" x2="590" y2="205"/><line x1="130" y1="205" x2="590" y2="205"/>
<rect class="d" x="270" y="95" width="180" height="60" rx="8"/><text class="t" x="285" y="118">dim_customer_history</text><text x="285" y="136">customer_sk (SCD2 version)</text>
<rect class="b" x="40" y="20" width="180" height="50" rx="8"/><text class="t" x="55" y="42">dim_limit_history</text><text x="55" y="58">customer_id, valid_from/to</text>
<rect class="b" x="500" y="20" width="180" height="50" rx="8"/><text class="t" x="515" y="42">fct_loans</text><text x="515" y="58">loan_id · customer_sk</text>
<rect class="b" x="40" y="180" width="180" height="50" rx="8"/><text class="t" x="55" y="202">fct_collections</text><text x="55" y="218">loan_id · customer_sk</text>
<rect class="b" x="500" y="180" width="180" height="50" rx="8"/><text class="t" x="515" y="202">fct_installments</text><text x="515" y="218">loan_id · customer_sk</text>
<rect class="d" x="290" y="0" width="140" height="34" rx="8"/><text class="t" x="330" y="22">dim_date</text>
</svg>
<p class="cap">Every fact links to the customer version (customer_sk) and to dim_date by date keys; installments and collections also link to their loan.</p>

<h2>7. Conventions</h2>
<ul>
<li>Names: <code>stg_</code> staging, <code>dim_</code>/<code>fct_</code> Silver star schema, <code>mart_</code> Gold; surrogate keys end in <code>_sk</code>, dates keys are <code>yyyymmdd</code> integers.</li>
<li>Money is <code>DECIMAL</code> in EGP; flags are 0/1 integers; every Gold table has <code>last_updated_at</code>.</li>
<li>Personal data (name, national ID, phone, e-mail) stays in Silver; apps show it full, masked or hidden by role.</li>
<li>Power BI model on Gold + Silver: 13 tables, 17 relationships, 33 DAX measures, 5 row-level-security roles.</li>
</ul>
""")

# ---------------------------------------------------------------- 04 UI-UX Design
A = ASSETS
ui = page("UI / UX Design", "Departments web app (Streamlit) and Power BI reports: users, principles, flows and screens", f"""
<h2>1. Users and their goals</h2>
{tbl(["Persona (role)", "Main goal", "Pages", "Personal data"], [
 ["Executive", "See the whole portfolio in one minute", "Executive, Customer 360, Lending, Collections, Risk, Retail, Snowflake data, Lending portfolio report", "masked"],
 ["Risk analyst", "Watch risk bands, migration, score quality", "Executive, Risk, Lending, Customer 360, Portfolio report", "masked"],
 ["Lending officer", "Check a customer's loans, limits and product performance", "Lending, Customer 360, Portfolio report", "masked"],
 ["Collections agent", "Work overdue loans in their segment", "Collections, Customer 360, Portfolio report (Mass segment only)", "full"],
 ["Customer service", "Answer a customer by ID", "Customer 360", "full"],
 ["Data / QA / BI engineers", "Keep the data fresh and correct", "Data quality, Operations jobs, Data layers, Snowflake data", "none / masked"],
 ["Administrator", "Manage users and access", "All pages + Users and roles", "full"],
])}

<h2>2. Design principles</h2>
<ul>
<li><b>Role first:</b> after sign-in the menu shows only the pages the role may open; a page outside the role is refused even by direct link.</li>
<li><b>Show the scope:</b> every page starts with a line saying the role, segments, governorates and whether names are masked.</li>
<li><b>Numbers first, then detail:</b> KPI cards at the top, gauges for rates against targets, then charts, then tables with CSV export (if allowed).</li>
<li><b>Bilingual:</b> Arabic (right-to-left) and English, switched in the sidebar; the choice is kept for the session.</li>
<li><b>Light and dark mode</b>, consistent colours: green = good, amber = watch, red = bad; risk bands LOW / MEDIUM / HIGH always in the same colours.</li>
<li><b>Trust signals:</b> the sidebar shows when Snowflake was last checked and when the data last changed.</li>
<li><b>Safe by default:</b> generic error on wrong login, lockout after 5 wrong tries, forced password change at first sign-in.</li>
</ul>

<h2>3. Key user flows</h2>
{tbl(["Flow", "Steps"], [
 ["Sign in", "Choose language → username + password → (first time) change password → landing page of the role"],
 ["Forgot password", "Enter username → choose verification (e-mail code or partial password) → set a new password"],
 ["Look up a customer", "Customer 360 → enter ID (CUST + 7 digits) → profile, loans, limits, risk history (names per role)"],
 ["Follow up collections", "Collections → recovery by DPD bucket and action → filter → export the list (if allowed)"],
 ["Point-in-time view (Power BI)", "Customer 360 page → move the As-of date back → risk band, score and limit on that date"],
 ["Run a data job (engineers)", "Operations → pick an allowed job (ingest, rebuild, tests, KPI…) → see the log; every action is audited"],
], keep=True)}

<h2>4. Screens: departments app</h2>
<div class="grid2"><div><img class="shot" src="{A}/app_login.png"><p class="cap">Sign-in (English)</p></div>
<div><img class="shot" src="{A}/app_login_ar.png"><p class="cap">Sign-in (Arabic, right-to-left)</p></div></div>
<img class="shot" src="{A}/app_executive.png"><p class="cap">Executive overview: KPI cards, gauges for NPL, recovery and default rate; scope line under the title; freshness in the sidebar.</p>
<div class="grid2"><div><img class="shot" src="{A}/app_lending.png"><p class="cap">Lending / Credit: product filter, sunburst by product and status, default-rate heatmap</p></div>
<div><img class="shot" src="{A}/app_collections.png"><p class="cap">Collections: recovery by DPD bucket and by action</p></div></div>
<div class="grid2"><div><img class="shot" src="{A}/app_risk.png"><p class="cap">Risk analytics: score distribution by band, default rate by band</p></div>
<div><img class="shot" src="{A}/app_portfolio.png"><p class="cap">Lending portfolio report (Snowflake Gold): tabs for quality, vintages, score validation, migration, limits</p></div></div>

<h2 class="pb">5. Screens: Power BI</h2>
<p>Four pages on one tested model (13 tables, 17 relationships, 33 measures, 50 visuals). Row-level security by segment (5 roles).</p>
<img class="shot" src="{A}/powerbi_executive.png" style="width:85%"><p class="cap">Executive</p>
<div class="grid2"><div><img class="shot" src="{A}/powerbi_customer360.png"><p class="cap">Customer 360 with the as-of date</p></div>
<div><img class="shot" src="{A}/powerbi_collections.png"><p class="cap">Collections</p></div>
<div><img class="shot" src="{A}/powerbi_risk.png"><p class="cap">Risk</p></div></div>

<h2>6. Usability and quality checks</h2>
<ul>
<li>Risk and rate charts carry their values and labels, not colour alone; the sidebar can be collapsed for more room.</li>
<li>Tested: 115 automated dashboard and operations tests (roles, RLS, masking, lockout, jobs).</li>
<li>One-click desktop launcher “FinTech Customer 360” for non-technical users.</li>
</ul>
<p class="small">Screens captured on {DATE} from the running app (role: Executive, names masked).</p>
""")

for name, html in [("02 - Stakeholder Analysis", stake), ("03 - Database Design", db), ("04 - UI-UX Design", ui)]:
    h = HERE / (name + ".html")
    h.write_text(html, encoding="utf-8")
    pdf = OUT / (name + ".pdf")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", h.as_uri()], check=True, capture_output=True, timeout=120)
    print(pdf.name, pdf.stat().st_size)
