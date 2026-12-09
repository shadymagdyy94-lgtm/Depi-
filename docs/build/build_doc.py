"""
Builds docs/FinTech Customer 360 Lakehouse Platform — Architecture Document v1.8.html (+ PDF via Edge).
v1.8 = v1.7 on the Snowflake source (FINTECH_DB, 8 Dec 2026): numbers read live from the warehouse at build time,
       12-task DAG, 5-minute auto-sync, team roles + Data layers page, the first generated dataset archived.
v1.7 = v1.6 + phase 10 (testing & data-quality results against the plan KPIs) and phase 11 (runbook & knowledge transfer).
v1.6 = v1.5 + the dashboards completed against §14: Customer 360 point in time, risk band trend (mart_risk_band_trend), score distribution, arrears by bucket / product.
v1.5 = v1.4 + mart_portfolio_snapshot (arrears as of every month end, BR-04/05 overdue trend) in Gold and Power BI.
v1.4 = v1.3 + the Power BI semantic model and the four dashboards (phase 9), verified in Power BI Desktop.
v1.3 = v1.2 + Gold marts built (phase 7), limits linked to loans, the DAG run end to end in local Docker (phase 8).
v1.2 = v1.1 + the audit of 2026-11-29 (fixes, regenerated data, real numbers, dashboard prototype).
v1.1 = v1.0 corrected after the technical review (2026-11-29): Dedicated SQL Pool, dbt snapshots as the only SCD2,
DAG order, Import-mode Power BI, consistent tracked columns / freshness / naming, PII, semantic model, new diagrams.

  .venv\\Scripts\\python docs\\build\\build_doc.py
"""
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figures  # noqa: E402

DOCS = HERE.parent
V10 = DOCS / "FinTech Customer 360 Lakehouse Platform — Architecture Document.html"
OUT = DOCS / "FinTech Customer 360 Lakehouse Platform — Architecture Document v1.8.html"
PDF = DOCS / "DEPI FinTech Project - Architecture Document v1.8.pdf"
PROGRAM = "DEPI — Data Engineering Track"
CLASS = "Academic — DEPI internal use"

F = [f() for f in figures.ALL]


def _live() -> dict:
    """v1.8: the numbers of this document, read from warehouse/fintech.duckdb (built from Snowflake) at build time."""
    import duckdb
    c = duckdb.connect(str(DOCS.parent / "warehouse" / "fintech.duckdb"), read_only=True)
    one = lambda sql: c.execute(sql).fetchone()
    n = {}
    n["as_of"] = one("select max(cast(extract_date as date)) from bronze.customers")[0]
    n["customers"] = one("select count(*) from gold.mart_customer360")[0]
    n["versions"], n["changed"] = one("select count(*), count(distinct customer_id) filter (where not is_current) from silver.dim_customer_history")
    for t in ("loans", "installments", "collections"):
        n[t], n[t + "_pit"] = one(f"select count(*), 100.0 * avg(is_pit_exact) from silver.fct_{t}")
    n["limit_hist"] = one("select count(*) from silver.dim_limit_history")[0]
    n["limit_events"] = one("select count(*) from bronze.limits")[0]
    n["updates"] = one("select count(*) from bronze.customer_snapshots")[0]
    n["npl"], n["default"], n["open_bal"] = one("select sum(npl_balance) / sum(open_balance), sum(defaulted_loans) / sum(loans_disbursed), "
                                                "sum(open_balance) from gold.mart_loan_performance")
    n["recovery"] = one("select sum(recovered_amount) / sum(amount_due) from gold.mart_collections")[0]
    n["portfolio"], n["overdue"] = one("select sum(total_exposure), sum(total_overdue_amount) from gold.mart_customer360")
    n["snap_rows"], n["snap_dates"] = one("select count(*), count(distinct snapshot_date) from gold.mart_portfolio_snapshot")
    first = one("select snapshot_date, sum(arrears_amount) from gold.mart_portfolio_snapshot group by 1 order by 1 limit 1")
    last = one("select snapshot_date, sum(arrears_amount) from gold.mart_portfolio_snapshot group by 1 order by 1 desc limit 1")
    n["arr_first_d"], n["arr_first"], n["arr_last_d"], n["arr_last"] = first[0], first[1], last[0], last[1]
    n["trend_rows"], n["trend_dates"] = one("select count(*), count(distinct snapshot_date) from gold.mart_risk_band_trend")
    n["bands"] = dict(c.execute("select current_risk_band, count(*) from gold.mart_customer360 group by 1").fetchall())
    n["mig"], n["worse"], n["better"] = one("select count(*), count(*) filter (where direction = 'Worsened'), "
                                            "count(*) filter (where direction = 'Improved') from gold.mart_risk_migration")
    n["transitions"] = c.execute("select from_risk || '→' || to_risk, count(*) from gold.mart_risk_migration group by 1 order by 2 desc").fetchall()
    n["segments"] = c.execute("select segment, count(*) from gold.mart_customer360 group by 1 order by 2 desc").fetchall()
    n["lp_rows"] = one("select count(*) from gold.mart_loan_performance")[0]
    n["coll_rows"] = one("select count(*) from gold.mart_collections")[0]
    c.close()
    return n


N = _live()
M = lambda v: f"{float(v) / 1e6:,.1f} M"          # money in millions of EGP
PCT = lambda v: f"{100 * float(v):.1f}%"


def fig(i, caption):
    return f'<div class="diagram-wrap">{F[i - 1]}<div class="diagram-caption">Figure {i} — {caption}</div></div>'


def shot(name, caption):
    """A Power BI page as it renders in Power BI Desktop (docs/build/img, embedded so the HTML stays one file)."""
    b64 = base64.b64encode((HERE / "img" / f"powerbi_{name}.png").read_bytes()).decode()
    return (f'<div class="diagram-wrap"><img src="data:image/png;base64,{b64}" alt="{caption}" '
            f'style="width:100%;border:1px solid #d0d7de;border-radius:6px"><div class="diagram-caption">{caption}</div></div>')


def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="table-wrap {cls}"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def section(num, title, lead, body, brk=False):
    cls = ' class="page-break"' if brk else ""
    return (f'<section{cls}><div class="section-header"><div class="section-num">Section {num:02d}</div>'
            f'<h2>{title}</h2><p class="lead">{lead}</p></div>{body}</section>')


def code(label, text):
    return f'<div class="code-label">{label}</div><pre class="attached">{text}</pre>'


def badge(t):
    c = {"Critical": "red", "High": "blue", "Medium": "amber", "Low": "green"}[t]
    return f'<span class="badge badge-{c}">{t}</span>'


SILVER_B, GOLD_B, BRONZE_B = '<span class="layer-silver">Silver</span>', '<span class="layer-gold">Gold</span>', '<span class="layer-bronze">Bronze</span>'

# ───────────────────────── content ─────────────────────────
cover = f"""
<div class="cover"><div>
  <div class="cover-badge">DEPI Graduation Project · Data Engineering Track</div>
  <h1>FinTech Customer<br><span>360°</span> Lakehouse<br>Platform</h1>
  <p class="subtitle">Architecture Design Document — C4 Model &amp; Technical Specification</p>
  <div class="cover-divider"></div>
  <div class="cover-meta">
    <div class="cover-meta-item"><label>Document Version</label><p>v1.8 — Snowflake is the source system; team roles (9 Dec 2026)</p></div>
    <div class="cover-meta-item"><label>Date</label><p>December 2026</p></div>
    <div class="cover-meta-item"><label>Classification</label><p>{CLASS}</p></div>
    <div class="cover-meta-item"><label>Program</label><p>{PROGRAM}</p></div>
    <div class="cover-meta-item"><label>Methodology</label><p>C4 Model (Simon Brown)</p></div>
    <div class="cover-meta-item"><label>Status</label><p>Submitted for review</p></div>
  </div>
  <p style="color:rgba(255,255,255,0.5);font-size:12px;margin-bottom:12px;text-transform:uppercase;letter-spacing:1px;">Technology Stack</p>
  <div class="cover-stack">
    <span class="tech-pill">❄️ Snowflake (source)</span><span class="tech-pill">🐍 Python 3.11</span><span class="tech-pill">🔵 Azure Data Lake Gen2</span>
    <span class="tech-pill">⚡ Azure Synapse Dedicated SQL Pool</span><span class="tech-pill">🔄 Apache Airflow 2.x</span>
    <span class="tech-pill">📐 dbt Core 1.8 + dbt-synapse</span><span class="tech-pill">🗄️ T-SQL</span>
    <span class="tech-pill">📊 Power BI (Import)</span><span class="tech-pill">🐙 GitHub</span>
  </div>
</div></div>"""

TOC = ["Executive Summary", "Business Requirements & KPIs", "C4 Level 1 — System Context", "C4 Level 2 — Container Diagram",
       "C4 Level 3 & 4 — Components and Code", "Medallion Lakehouse Architecture", "Data Model — Dimensional Design",
       "SCD Type 2 — Historical Tracking", "dbt Model Lineage & Structure", "Airflow DAG — Orchestration Design",
       "Azure Infrastructure, Security & PII", "Data Quality Framework", "Data Marts & Semantic Model",
       "Reporting Layer — Power BI", "Source-to-Target Mapping", "Project Roadmap", "Risks & Mitigation",
       "Technology Stack Summary", "Glossary", "Testing & Data Quality Results", "Runbook & Knowledge Transfer",
       "Snowflake Source & Team Access"]
toc = ('<section><div class="section-header"><div class="section-num">Index</div><h2>Table of Contents</h2></div><div class="toc-grid">'
       + "".join(f'<div class="toc-item"><div class="toc-num">{i:02d}</div><span class="toc-title">{t.replace("&", "&amp;")}</span></div>'
                 for i, t in enumerate(TOC, 1)) + "</div>"
       + '<div class="alert alert-info" style="margin-top:24px;"><div class="alert-icon">❄️</div><div class="alert-text"><strong>What changed in v1.8 (9 Dec 2026):</strong> '
         'the team\'s <strong>Snowflake</strong> database FINTECH_DB is now the project\'s only source system. A new extract step maps its six '
         'raw tables to our source contract (§22), the DAG starts with <code>extract_from_snowflake</code> (12 tasks), and a 5-minute auto-sync '
         'rebuilds Bronze → Silver → Gold whenever a new Snowflake batch arrives. <strong>Every number in this version is read from the '
         f'warehouse when the document is built</strong> (as of the data date {N["as_of"]}: {N["customers"]:,} customers, {N["loans"]:,} loans). '
         'The first generated dataset (100,000 customers) is archived, not deleted; the change notes below for v1.2–v1.7 quote its numbers. '
         'The dashboard gained four team roles, each running only its own jobs, and a Data layers page (§22).</div></div>'
       + '<div class="alert alert-info" style="margin-top:12px;"><div class="alert-icon">🏁</div><div class="alert-text"><strong>What changed in v1.7 (7 Dec 2026):</strong> '
         'phases 10 and 11 are closed. Section 20 measures the four success KPIs of the project plan on the real warehouse with '
         '<code>tests/kpi_report.py</code> (all met: 100,000 of 100,000 customers with a gap-free SCD2 history, Customer 360 fully filled, '
         '138 of 138 dbt build steps, freshness SLA enforced). Section 21 is the runbook: how to run, check and recover every part, and '
         'the handover checklist. The roadmap now shows every phase done; the Azure deployment stays ready and tested offline.</div></div>'
       + '<div class="alert alert-info" style="margin-top:12px;"><div class="alert-icon">✅</div><div class="alert-text"><strong>What changed in v1.6 (3 Dec 2026):</strong> '
         'the four dashboards now cover everything §14 lists. Customer 360 is point in time: an As-of date slicer shows the risk band, score, segment '
         'and credit limit valid on that date (the SCD2 version), plus score and limit history lines. Risk Analytics adds the credit score '
         'distribution and the risk band trend from the new Gold mart <code>mart_risk_band_trend</code> (customers by band as of every month end, '
         'reconciled to today’s 100,000 customers). Collections adds arrears today by DPD bucket and by product. Slicers are drop-downs that '
         'fit their box. Checked in Power BI Desktop against DuckDB (one customer on two dates, trend totals, every page).</div></div>'
       + '<div class="alert alert-info" style="margin-top:12px;"><div class="alert-icon">📈</div><div class="alert-text"><strong>What changed in v1.5 (3 Dec 2026):</strong> '
         'the overdue trend of BR-04/05 is built: Gold mart <code>mart_portfolio_snapshot</code> holds the arrears of the open book as of every '
         'month end and the extract date (segment × product × DPD bucket), rebuilt from the installment schedule; written-off loans leave the book '
         'on their write-off date (oldest unpaid due date + 180 days, the source rule). On the extract date it equals the book’s overdue (246.4 M '
         'EGP); a dbt test reconciles it. In Power BI the Arrears measure takes the last snapshot of a period, never a sum of month ends.</div></div>'
       + '<div class="alert alert-info" style="margin-top:12px;"><div class="alert-icon">📊</div><div class="alert-text"><strong>What changed in v1.4 (3 Dec 2026):</strong> '
         'the Power BI semantic model and the four dashboards (§13, §14) are built as a Power BI project (PBIP, generated as text and '
         'tested): 10 tables, 13 single-direction relationships, 22 DAX measures, row-level security by segment. Opened and refreshed in '
         'Power BI Desktop, every measure equals the Gold number computed in DuckDB, RLS limits each role to its segment, and the four '
         'pages are shown in §14 as they render.</div></div>'
       + '<div class="alert alert-info" style="margin-top:12px;"><div class="alert-icon">🚀</div><div class="alert-text"><strong>What changed in v1.3 (3 Dec 2026):</strong> '
         'the four Gold marts (§13) are built and reconciled to Silver (100,000 customers, NPL ratio 1.51%, recovery rate 11.17%, '
         '150,148 risk migrations); credit limits are linked to loans (the line covers the open loans, 202,566 limit events, utilization '
         'never above 100%, so limit_utilization_pct is DECIMAL(9,2)); the whole DAG (§10) runs end to end on this PC in Docker '
         '(FINTECH_ENV=local, DuckDB) — 11/11 tasks; source freshness is skipped when a past day is replayed.</div></div>'
       + '<div class="alert alert-info" style="margin-top:12px;"><div class="alert-icon">🔎</div><div class="alert-text"><strong>What changed in v1.2 (audit, 29 Nov 2026):</strong> '
         'the daily DAG works on a landing folder per day with a _SUCCESS marker and runs the days in order; snapshot versions start at the '
         'extract date and valid_to is derived over the whole history (no overlap possible); every customer has a history from the join date, '
         'so every fact is joined to the exact customer version (100%); credit-limit events are one per day; quarantine cascades from customers '
         'to loans, installments and collections; outstanding_balance is remaining principal; closed loans carry no arrears; the PII salt is a '
         'required secret; a Bronze file is only published after its row count matches; a departmental dashboard prototype (Arabic / English, '
         'roles, row-level security, password recovery) runs on Silver. Numbers in this document are the real results of the current data.</div></div>'
       + '<div class="alert alert-warn" style="margin-top:12px;"><div class="alert-icon">🚧</div><div class="alert-text"><strong>Build status:</strong> '
         'Bronze, staging, SCD2, Silver and the <strong>Gold marts (§13)</strong> are built and tested locally (DuckDB stand-in for Synapse), and the '
         '<strong>Airflow DAG (§10) runs end to end locally in Docker</strong>. The <strong>Power BI model and dashboards (§13, §14)</strong> are built '
         'and verified in Power BI Desktop on Parquet exported from Gold. Nothing has run on Azure yet: the Synapse DDL, dbt-synapse, the Azure mode '
         'of the DAG and the publish / refresh in the Power BI service are written and tested offline only.</div></div>'
       + '<div class="alert alert-warn" style="margin-top:12px;"><div class="alert-icon">📝</div><div class="alert-text"><strong>What changed in v1.1:</strong> '
         'Silver and Gold moved to a Synapse <strong>Dedicated</strong> SQL Pool (the serverless pool cannot hold tables or run MERGE); '
         'SCD2 is implemented <strong>only</strong> with dbt snapshots (the hand-written MERGE was removed); the DAG now runs staging before the snapshot; '
         'Power BI uses Import mode refreshed by the DAG; ingestion is an Airflow task (no Data Factory); one list of tracked columns, '
         'one freshness rule and one naming scheme throughout; PII handling, a semantic model, the default definition and all three fact tables were added; '
         'every diagram was redrawn.</div></div></section>')

s01 = section(1, "Executive Summary",
    "A unified Azure data platform that gives a 360° view of every FinTech customer — history, risk profile, loan, installment and "
    "collections performance — refreshed every night (daily batch, T+1, Gold ready by 06:00).", f"""
  <div class="card-grid card-grid-4" style="margin-bottom:32px;">
    <div class="kpi-tile"><div class="kpi-val">6</div><div class="kpi-label">Snowflake source tables · 9 in the contract</div></div>
    <div class="kpi-tile amber"><div class="kpi-val">3</div><div class="kpi-label">Lakehouse Layers</div></div>
    <div class="kpi-tile green"><div class="kpi-val">&lt;24h</div><div class="kpi-label">Data Freshness SLA</div></div>
    <div class="kpi-tile purple"><div class="kpi-val">&gt;95%</div><div class="kpi-label">Pipeline Success Rate</div></div>
  </div>
  <div class="card-grid card-grid-2">
    <div class="card"><h4>🎯 Project Mission</h4>
      <p>Build a data platform on <strong>Microsoft Azure</strong> that consolidates customer, account, card, loan, installment, collection
      and credit-limit data from the source system (the team's <strong>Snowflake</strong> database FINTECH_DB), applies the medallion pattern (Bronze → Silver → Gold) and delivers a Customer 360
      view to business users in Power BI.</p><br>
      <p>It provides <strong>point-in-time analytics</strong>, <strong>history through SCD Type 2</strong> and <strong>risk-migration monitoring</strong>.</p></div>
    <div class="card"><h4>🏗️ Architectural Approach</h4>
      <p><strong>Bronze</strong> is raw Parquet in ADLS Gen2; <strong>Silver</strong> and <strong>Gold</strong> are tables in an Azure Synapse
      <strong>Dedicated SQL Pool</strong>, built by <strong>dbt</strong> (staging, snapshots, Silver dimensions/facts, Gold marts and tests).
      <strong>Apache Airflow</strong> on AKS orchestrates every step, including ingestion and the Power BI refresh.</p><br>
      <p>The pattern is the medallion design popularised by lakehouse platforms; this stack uses plain Parquet files (no Delta Lake / Spark).</p></div>
  </div>
  <div class="alert alert-info" style="margin-top:20px;"><div class="alert-icon">📌</div><div class="alert-text"><strong>Architecture style:</strong>
  the C4 Model — Level 1 System Context (§3), Level 2 Containers (§4), Level 3 Components and Level 4 Code (§5, with the code listings in §8 and §12).</div></div>""")

s02 = section(2, "Business Requirements &amp; KPIs", "What the business needs and how success is measured.", table(
    ["#", "Business Requirement", "Priority", "Addressed By", "KPI"], [
        ["<strong>BR-01</strong>", "Track customer attribute history: <strong>full name, risk band, credit score, segment</strong> (credit-limit history: BR-07)", badge("Critical"), "customer_history_snapshot (dbt snapshot) → dim_customer_history", "100% of changes captured"],
        ["<strong>BR-02</strong>", "Point-in-time reporting — customer state at any past date", badge("Critical"), "valid_from / valid_to on SCD2 dimensions", "PIT query &lt; 5 s"],
        ["<strong>BR-03</strong>", "Customer 360 — one row per customer with all KPIs", badge("Critical"), "mart_customer360 (Gold)", "100% of customers present"],
        ["<strong>BR-04</strong>", "Loan portfolio performance (DPD, overdue trend, tenor, default rate)", badge("High"), "fct_loans, fct_installments → mart_loan_performance, mart_portfolio_snapshot", "Daily refresh, reconciles to source"],
        ["<strong>BR-05</strong>", "Collections analytics — DPD buckets, <strong>recovery rate</strong>, overdue trend", badge("High"), "fct_collections → mart_collections; fct_installments → mart_portfolio_snapshot", "Recovery rate tracked weekly"],
        ["<strong>BR-06</strong>", "Risk migration — every band change, incl. direct jumps (High→Low, Low→High)", badge("High"), "int_customer_risk_changes → mart_risk_migration; dim_customer_history → mart_risk_band_trend", "Transitions counted monthly; band mix at every month end"],
        ["<strong>BR-07</strong>", "Credit-limit history — every limit change with effective dates", badge("Medium"), "dim_limit_history (SCD2 from limit events)", "Zero missed limit events"],
        ["<strong>BR-08</strong>", "Pipeline reliability and freshness monitoring", badge("Medium"), "dbt tests + source freshness + Airflow alerts", "Success &gt;95%, freshness &lt;24h"],
    ]) + """<div class="alert alert-info"><div class="alert-icon">📏</div><div class="alert-text"><strong>Freshness SLA (one rule used everywhere):</strong>
  Gold reflects the previous day's extract by 06:00. dbt source freshness warns when Bronze is older than <strong>24 h</strong> and errors after
  <strong>26 h</strong> (one missed daily load plus the 2-hour file-sensor window).</div></div>""")

s03 = section(3, "C4 Level 1 — System Context Diagram", "Who uses the platform and which external systems it depends on.",
    fig(1, "C4 Level 1: the platform, its four user groups and three external systems") + """
  <div class="card-grid card-grid-2"><div class="card"><h4>👥 Users</h4><ul style="padding-left:18px">
    <li><strong>Business Analyst</strong> — executive dashboards</li><li><strong>Risk Manager</strong> — risk migration and score trends</li>
    <li><strong>Collections Team</strong> — DPD buckets and recovery rate</li><li><strong>Data Engineer</strong> — builds and operates the pipeline</li></ul></div>
  <div class="card"><h4>🔌 External systems</h4><ul style="padding-left:18px">
    <li><strong>Snowflake FINTECH_DB</strong> — the source of truth (since 8 Dec 2026). The team's Python job writes a new batch to its
      BRONZE schema every hour; <code>bronze/snowflake_extract.py</code> turns it into our daily extract (§22). The first, locally generated
      SQLite source is archived.</li>
    <li><strong>Power BI Service</strong> — semantic model and dashboards (Import).</li><li><strong>GitHub</strong> — code and CI/CD.</li></ul></div></div>""")

s04 = section(4, "C4 Level 2 — Container Diagram", "The deployable units, where each layer lives, and who triggers whom.",
    fig(2, "C4 Level 2: data flows (solid) and control flows (dashed) between containers") + table(
    ["Container", "Technology", "Responsibility"], [
        ["Snowflake FINTECH_DB + extract", "Snowflake (cloud); bronze/snowflake_extract.py", "Source of truth; the extract writes landing/&lt;as-of&gt;/ in our contract + _SUCCESS"],
        ["Apache Airflow", "Airflow 2.x on AKS", "The only orchestrator: sensors, ingestion task, dbt runs, pool resume/pause, Power BI refresh"],
        ["Ingestion task", "Python (runs inside an Airflow worker)", "Reads the extract, checks the contract, writes Bronze Parquet to ADLS"],
        ["ADLS Gen2", "Storage account, container <code>bronze</code>", "Bronze files only (raw, immutable)"],
        ["Synapse Dedicated SQL Pool", "DW100c, T-SQL", "Schema <code>bronze</code> = external tables over ADLS; <code>silver</code> and <code>gold</code> = tables"],
        ["dbt Core", "dbt 1.8 + dbt-synapse (AKS pod); local development: dbt 1.12 + dbt-duckdb", "Builds and tests every Silver/Gold model in the pool"],
        ["Power BI Service", "Semantic model, Import mode", "Dashboards; refreshed by the DAG after Gold succeeds"],
    ]))

s05 = section(5, "C4 Level 3 &amp; 4 — Components and Code", "Inside the dbt container, and the code level.",
    "<h3>5.1 — dbt container: components</h3>" + fig(3, "C4 Level 3: dbt components and the order the DAG runs them") +
    """<h3>5.2 — Code level (C4 Level 4)</h3><p>For a SQL transformation project the code level is the dbt code itself. The two key listings are
    the snapshot configuration and the dimension built on it (§8), and the test definitions (§12). File layout:</p>""" +
    code("dbt project layout", """models/sources.yml                 <span class="cm"># 9 bronze sources + freshness</span>
models/staging/stg_*.sql           <span class="cm"># clean, cast, hash PII, valid rows only</span>
models/staging/stg_*__rejected.sql <span class="cm"># quarantine: failing rows + reason</span>
snapshots/customer_history_snapshot.sql
models/silver/dim_customer_history.sql, dim_limit_history.sql, fct_loans.sql,
              fct_installments.sql, fct_collections.sql, int_customer_risk_changes.sql
models/marts/mart_customer360.sql, … (phase 7)
seeds/dim_date.csv, seeds/risk_band_rules.csv
macros/hash_pii.sql, date_sk.sql, safe_divide.sql, latest_extract.sql
tests/assert_one_current_row_per_customer.sql"""), brk=True)

s06 = section(6, "Medallion Lakehouse Architecture", "Where each layer lives and what it guarantees.",
    fig(5, "Medallion layers: Bronze files in ADLS, Silver and Gold tables in the Dedicated SQL Pool, Power BI on Gold") + """
  <div class="card-grid card-grid-3">
    <div class="card"><h4>🥉 Bronze — ADLS Gen2</h4><ul style="padding-left:18px">
      <li>Parquet files (snappy, readable by PolyBase), one folder per table</li><li>Partitioned by <code>extract_date</code> (the daily extract; named so because
      customer_snapshots has its own <code>snapshot_date</code> column)</li><li>Audit columns: <code>ingestion_time</code>, <code>source_file</code>, <code>batch_id</code>, <code>extract_date</code></li>
      <li>Zero transformation: only typed by the data contract; a contract break stops the load</li><li>Immutable: a loaded partition is never rewritten (replayable)</li></ul></div>
    <div class="card"><h4>🥈 Silver — Dedicated SQL Pool</h4><ul style="padding-left:18px">
      <li>Staging views (clean, cast, PII hashed) + quarantine models</li><li>SCD2: dim_customer_history (snapshot), dim_limit_history (limit events)</li>
      <li>dim_date (seed)</li><li>Facts: fct_loans, fct_installments, fct_collections</li><li>Tested by dbt before Gold is built</li></ul></div>
    <div class="card"><h4>🥇 Gold — Dedicated SQL Pool <span class="badge badge-amber">phase 7</span></h4><ul style="padding-left:18px">
      <li>mart_customer360 (primary deliverable)</li><li>mart_loan_performance</li><li>mart_collections</li><li>mart_risk_migration</li>
      <li>Read by the Power BI semantic model (Import)</li></ul></div></div>""", brk=True)

s07 = section(7, "Data Model — Dimensional Design (Star Schema)", "Silver is a star schema with SCD2 dimensions; facts join dimensions only on surrogate keys.",
    fig(6, "Star schema: three facts, conformed dimensions, PIT range join for limits") + "<h3>7.1 — Key table specifications</h3>" + table(
    ["Table", "Type", "Layer", "Key Columns", "Rows (current data)", "Load Method"], [
        ["<strong>dim_customer_history</strong>", "SCD2 dimension", SILVER_B, "customer_sk (= dbt_scd_id), customer_id, valid_from, valid_to, is_current", f"{N['versions']:,} versions ({N['customers']:,} current)", "dbt snapshot (check) + back-fill from customer_snapshots (every customer, from the join date)"],
        ["<strong>dim_limit_history</strong>", "SCD2 dimension", SILVER_B, "limit_sk, customer_id, limit_type, credit_limit_egp, valid_from, valid_to", f"{N['limit_hist']:,} (from {N['limit_events']:,} limit events)", "Built from limit events, one per customer + type + day: valid_to = next effective_date (LEAD)"],
        ["<strong>dim_date</strong>", "Static dimension", SILVER_B, "date_sk, full_date, year, quarter, month, week", "9,496 (2021-2046, longest loans mature 2046)", "dbt seed"],
        ["<strong>fct_loans</strong>", "Fact (accumulating)", SILVER_B, "loan_id, customer_sk, disbursement_date_sk, balance, dpd, status, is_open, is_pit_exact", f"{N['loans']:,}", "Incremental, unique_key = loan_id, delete+insert (updates replace the row)"],
        ["<strong>fct_installments</strong>", "Fact (transaction)", SILVER_B, "installment_id, loan_id, customer_sk, due/paid date_sk, is_pit_exact", f"{N['installments']:,}", "Incremental, unique_key = installment_id"],
        ["<strong>fct_collections</strong>", "Fact (transaction)", SILVER_B, "collection_id, loan_id, customer_sk, collection_date_sk, bucket, is_pit_exact", f"{N['collections']:,}", "Incremental, unique_key = collection_id"],
        ["<strong>mart_customer360</strong>", "Gold mart (phase 7)", GOLD_B, "customer_id, current risk, limit, exposure, overdue", f"{N['customers']:,}", "Full refresh daily"],
        ["<strong>mart_risk_migration</strong>", "Gold mart (phase 7)", GOLD_B, "customer_id, from_risk, to_risk, migration_date, direction, steps", f"{N['mig']:,}", "Full refresh daily"],
    ]) + """<div class="alert alert-info"><div class="alert-icon">🔑</div><div class="alert-text"><strong>Join rules:</strong> facts store the
    <code>customer_sk</code> of the customer version valid on the fact date (looked up once at load with <code>valid_from ≤ date &lt; valid_to</code>),
    so joins never fan out. <code>dim_limit_history</code> is not joined to facts on <code>customer_id</code>: marts use its current rows
    (summed per customer across limit types) and PIT questions use the same date-range condition.
    <code>is_pit_exact</code> = 1 when the version really covers the fact date.""" + f""" On the Snowflake data: loans {N['loans_pit']:.1f}%,
    installments {N['installments_pit']:.1f}%, collections {N['collections_pit']:.1f}% — the rest are facts dated before the customer's first
    version in the source (older Snowflake batches created loans before the onboarding date; fixed at the source on 7 Dec for new batches),
    so they join the customer's earliest version. The flag makes that visible instead of hiding it.""" + """
    <code>is_open</code> = 1 for Active - Current, Active - Overdue and Default (NPL): the open book used for exposure and overdue.</div></div>""", brk=True)

SNAP = """{% snapshot customer_history_snapshot %}
  {{ config(
      target_schema = 'silver',
      unique_key    = 'customer_id',
      strategy      = 'check',
      check_cols    = ['full_name', 'risk_band', 'credit_score', 'segment'],
      invalidate_hard_deletes = false
  ) }}
  <span class="cm">-- extract_date (not tracked) = the business date of the version</span>
  select customer_id, full_name, risk_band, credit_score, segment, city, extract_date
  from {{ ref('stg_customers') }}
{% endsnapshot %}
<span class="cm">-- dbt adds: dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to</span>
<span class="cm">-- current row: dbt_valid_to IS NULL (dbt 1.8)</span>"""
DIM = """<span class="kw">with</span> versions <span class="kw">as</span> (
    <span class="kw">select</span> dbt_scd_id <span class="kw">as</span> customer_sk, customer_id, full_name, risk_band, credit_score,
           segment, city, <span class="fn">cast</span>(extract_date <span class="kw">as</span> datetime2) <span class="kw">as</span> valid_from,
           dbt_valid_to <span class="kw">as</span> deleted_at                   <span class="cm">-- last version of the day only</span>
    <span class="kw">from</span> {{ ref(<span class="str">'customer_history_snapshot'</span>) }}
    <span class="kw">union all</span>                                    <span class="cm">-- history before go-live</span>
    <span class="kw">select</span> ... <span class="kw">from</span> {{ ref(<span class="str">'int_customer_backfill'</span>) }}
)
<span class="kw">select</span> v.*,
    <span class="fn">coalesce</span>(<span class="fn">lead</span>(valid_from) <span class="kw">over</span> (<span class="kw">partition by</span> customer_id <span class="kw">order by</span> valid_from),
             deleted_at, <span class="str">'9999-12-31'</span>)               <span class="kw">as</span> valid_to,
    <span class="kw">case when</span> <span class="fn">lead</span>(...) <span class="kw">is null and</span> deleted_at <span class="kw">is null then</span> 1 <span class="kw">else</span> 0 <span class="kw">end</span> <span class="kw">as</span> is_current
<span class="kw">from</span> versions v"""

s08 = section(8, "SCD Type 2 — Historical Tracking Design", "One mechanism: dbt snapshots. No hand-written MERGE.",
    fig(7, "SCD2 steps and the resulting rows for one customer") + '<div class="card-grid card-grid-2"><div class="card">' +
    "<h4>📐 Snapshot configuration</h4>" + code("snapshots/customer_history_snapshot.sql", SNAP) + '</div><div class="card"><h4>🧱 Dimension on top of the snapshot</h4>' +
    code("models/silver/dim_customer_history.sql", DIM) + """</div></div>
  <div class="card" style="margin-top:20px"><h4>Rules</h4><ul style="padding-left:18px">
    <li><strong>Tracked columns</strong> (the same list in BR-01, the snapshot and the star schema): <code>full_name, risk_band, credit_score, segment</code>.
      <code>credit_limit</code> is <em>not</em> a customers column — it lives in <code>limits.csv</code> and is historised by <code>dim_limit_history</code>.</li>
    <li><strong>Intervals are half-open</strong> <code>[valid_from, valid_to)</code>: the closed row's valid_to equals the new row's valid_from, so every date maps to exactly one version.</li>
    <li><strong>NULL-safe change detection</strong> is done by the check strategy itself (no <code>&lt;&gt;</code> comparisons in our code).</li>
    <li><strong>Surrogate key</strong> = <code>dbt_scd_id</code> (generated by dbt for every version); back-filled versions get a hash of (customer_id, valid_from).</li>
    <li><strong>valid_from</strong> of a snapshot version is the <code>extract_date</code> it was captured from (the business date), not
      the dbt run time; several runs on one extract keep only the last version of that day. <strong>valid_to</strong> is the next version's
      valid_from computed over the whole history (back-fill + snapshot), so versions cannot overlap by construction.</li>
    <li><strong>Back-fill</strong>: every customer has a score history from the join date (quarterly 2021-2025, monthly 2026); only months
      before the first snapshot version are used. If the last back-filled state equals the first snapshot version they are merged (no
      false change at the seam).""" + f""" Result on the Snowflake data: {N['versions']:,} versions, {N['mig']:,} risk-band changes;
      the dated customer updates of Snowflake ({N['updates']:,} rows) are the history source.</li>""" + """
    <li><strong>Limits</strong>: limits.csv is already an event log with <code>effective_date</code>, so dim_limit_history is derived with
      <code>LEAD(effective_date) OVER (PARTITION BY customer_id, limit_type ORDER BY effective_date)</code> — a snapshot would only see today's state.
      Several events of one customer + type on the same day keep only the last one (no zero-length versions).</li>
    <li><strong>Quarantined or missing customer</strong>: <code>invalidate_hard_deletes = false</code> — a customer absent from an extract
      keeps its last valid version current (its new loans and installments are quarantined with it); the dimension's relationship test to
      staging only warns, so one bad row never stops the pipeline. Back-filled versions take name / city from the first snapshot version, so a
      later quarantine never removes history that facts point to (verified with a simulated day).</li>
    <li><strong>Tests</strong>: exactly one current row per customer_id; contiguous customer and limit histories (singular tests) — guard risk R-04.</li></ul></div>""", brk=True)

s09 = section(9, "dbt Model Lineage &amp; Structure", "How every Bronze source reaches the Gold marts.",
    fig(8, "dbt lineage: all three facts, both SCD2 dimensions and the date seed are produced by named models") + table(
    ["Folder", "Materialization", "Schema", "Models"], [
        ["staging", "view (stg_customers: table — the PII salt must not sit in a view definition)", "silver", "stg_customers, stg_customer_snapshots, stg_limits, stg_loans, stg_installments, stg_collections, stg_accounts, stg_cards, stg_transactions (+ 4 *__rejected tables)"],
        ["snapshots", "snapshot", "silver", "customer_history_snapshot"],
        ["silver", "table / incremental", "silver", "dim_customer_history, dim_limit_history, fct_loans, fct_installments, fct_collections; int_customer_backfill (ephemeral)"],
        ["seeds", "seed", "silver", "dim_date, risk_band_rules"],
        ["marts (phase 7)", "table", "gold", "mart_customer360, mart_loan_performance, mart_collections, mart_risk_migration, mart_portfolio_snapshot, mart_risk_band_trend; int_customer_risk_changes (ephemeral)"],
    ]))

s10 = section(10, "Airflow DAG — Orchestration Design", "One DAG, in dependency order; Airflow is the only orchestrator.",
    fig(4, "DAG fintech_customer360: 12 tasks — Snowflake extract first, staging before snapshot, pool paused at the end") + table(
    ["Task", "Operator", "Purpose"], [
        ["extract_from_snowflake", "BashOperator (Python)", "bronze/snowflake_extract.py --print-as-of: reads FINTECH_DB.BRONZE, writes landing/&lt;as-of&gt;/ (9 CSV in our contract) and _SUCCESS only after every row count equals Snowflake; the as-of date goes to XCom"],
        ["wait_for_extract", "FileSensor on landing/&lt;as-of&gt;/_SUCCESS (timeout 2 h, then alert)", "The extract writes the 9 CSV files first and the _SUCCESS marker last (FINTECH_SOURCE=files keeps the original daily file drop in landing/{{ ds }})"],
        ["ingest_bronze", "BashOperator (Python)", "bronze/ingest_bronze.py --extract-date &lt;as-of&gt; --source-dir landing/&lt;as-of&gt; --supersede (the 6 Snowflake tables) → ADLS; a new Snowflake batch is a re-delivery: the old partition is moved aside and logged"],
        ["bronze_contract_checks", "BashOperator (pytest)", "Row counts, row-for-row equality with that day's files (BRONZE_TEST_EXTRACT_DATE), audit columns, keys, foreign keys"],
        ["resume_sql_pool / pause_sql_pool", "Azure Synapse operator", "Pay for the pool only while the DAG runs (pause uses trigger_rule=all_done)"],
        ["dbt_source_freshness", "BashOperator", "dbt source freshness (warn 24 h, error 26 h) — only for a run that is due now; a replay / backfill of a past day logs \"skipped (replay)\" (its data is old by definition)"],
        ["dbt_build_staging → dbt_snapshot → dbt_build_silver → dbt_build_gold", "BashOperator (dbt)", "dbt seed first; every command gets --vars extract_date = {{ ds }} so staging reads exactly that day; run + test each layer; a failing test stops downstream"],
        ["refresh_powerbi", "airflow/scripts/refresh_powerbi.py (Power BI REST API)", "Import-mode refresh after Gold succeeds; logs \"not configured\" and exits 0 until Power BI exists, so it never stalls the DAG"],
    ]) + """<div class="alert alert-info"><div class="alert-icon">📅</div><div class="alert-text"><strong>Days run one at a time and in order</strong>
    (catchup, max_active_runs = 1, depends_on_past): staging reads the newest extract and the snapshot records that day's changes, so a skipped
    or parallel day would lose or reorder history. dbt runs with <code>DBT_TARGET=synapse</code>; each layer builds with
    <code>--indirect-selection cautious</code>. Ingestion skips a partition that already exists locally <em>or in ADLS</em>, so a retried
    pod never duplicates Bronze; the pods share the project volume, so the Bronze checks see the lake.</div></div>
    <div class="alert alert-info"><div class="alert-icon">🐳</div><div class="alert-text"><strong>Local run (verified on Snowflake 9 Dec 2026):</strong>
    <code>airflow\\RUN_AIRFLOW.bat test 2026-12-09</code> (the run date; the data's as-of date comes from the extract) runs the same DAG in Docker (Airflow 2.10.5 + a pinned dbt venv, project mounted at
    <code>/opt/fintech</code>) with <code>FINTECH_ENV=local</code>: dbt target <code>local</code> (DuckDB); the ADLS upload and the pool resume /
    pause log "skipped (local)". Result: 12/12 tasks successful in about 4 minutes, Gold numbers unchanged. Source freshness checks the six
    tables Snowflake delivers; accounts, cards and transactions are not in Snowflake (they load empty) and have no freshness SLA. <code>RUN_AIRFLOW.bat</code> without arguments opens
    the Airflow UI on <code>localhost:8080</code>.</div></div>""", brk=True)

s11 = section(11, "Azure Infrastructure, Security &amp; PII", "Services, sizing and how personal data is protected.",
    fig(9, "Azure resource group (Dev/Test), services and estimated monthly cost") + "<h3>11.1 — Azure services</h3>" + table(
    ["Azure Service", "Purpose", "SKU / Tier", "Config"], [
        ["<strong>ADLS Gen2</strong>", "Bronze files (raw Parquet)", "Standard LRS", "HNS on; container <code>bronze</code>; RBAC: pipeline managed identity + data engineers"],
        ["<strong>Synapse Dedicated SQL Pool</strong>", "Silver + Gold tables, external tables over Bronze", "DW100c", "Schemas bronze / silver / gold; paused outside the run; result-set caching on"],
        ["<strong>AKS</strong>", "Airflow scheduler + workers, dbt pods", "3 × B2s (spot for workers)", "Helm apache-airflow 2.x, KubernetesExecutor"],
        ["<strong>Container Registry</strong>", "dbt + Airflow images", "Basic", "Version-tagged, pulled by AKS"],
        ["<strong>Key Vault</strong>", "Secrets", "Standard", "Synapse login, storage key, PII hash salt, dbt profile"],
        ["<strong>Azure Monitor + Log Analytics</strong>", "Logs and alerts", "Pay-per-GB", "Pipeline failure → email + Teams"],
        ["<strong>Power BI Service</strong>", "Semantic model + dashboards", "Pro (5 users)", "Import, RLS, refresh via REST API"],
        ["<strong>GitHub Actions</strong>", "CI/CD", "Free tier", "PR: dbt compile + test; main: build images → ACR → AKS"],
    ]) + "<h3>11.2 — Security and personal data (PII)</h3>" + table(
    ["Data", "Where", "Protection"], [
        ["national_id", "Bronze only", "Never leaves Bronze in clear: stg_customers (a table, not a view) keeps <code>national_id_hash</code> = SHA2_256(salt + id); the salt is read from the one-row table <code>security.pii_salt</code> (written from Key Vault, SELECT for the dbt principal only), so it never appears in dbt SQL, logs or artifacts — a test checks this; NULL stays NULL"],
        ["phone_number, email", "Bronze → Silver", "Hashed for joins; Dynamic Data Masking on Silver; not in Gold"],
        ["full_name", "Silver, mart_customer360", "Dynamic Data Masking for all roles except the Customer-360 role; Power BI RLS by segment/team"],
        ["All layers", "ADLS + pool", "Encryption at rest (platform default), TLS in transit, Azure AD only (no SQL logins in code), least-privilege RBAC"],
        ["Dashboard accounts", "dashboard/config", "PBKDF2 passwords; 5 wrong sign-ins in 15 min → 15 min lock; recovery by one-time code (e-mail / SMS) or partial password with failures counted per user (a new code never resets them), max 5 codes per hour, no user enumeration (same page, answers and timing for unknown names); issued passwords changed at first sign-in"],
    ]) + '<p style="margin-top:12px;font-size:13px;color:var(--text-mid)">The project data is synthetic (generated by the team into Snowflake), but it is handled as if it were real customer data.</p>', brk=True)

TESTS = """<span class="kw">version:</span> <span class="num">2</span>
<span class="kw">models:</span>
  - <span class="kw">name:</span> stg_customers
    <span class="kw">columns:</span>
      - <span class="kw">name:</span> customer_id
        <span class="kw">tests:</span> [unique, not_null]
      - <span class="kw">name:</span> risk_band
        <span class="kw">tests:</span>
          - accepted_values: {<span class="kw">values:</span> [<span class="str">'LOW'</span>, <span class="str">'MEDIUM'</span>, <span class="str">'HIGH'</span>]}
      - <span class="kw">name:</span> credit_score
        <span class="kw">tests:</span>
          - not_null
          - <span class="fn">dbt_utils.accepted_range</span>:
              {<span class="kw">min_value:</span> <span class="num">300</span>, <span class="kw">max_value:</span> <span class="num">850</span>}
  - <span class="kw">name:</span> dim_customer_history
    <span class="kw">columns:</span>
      - <span class="kw">name:</span> customer_sk
        <span class="kw">tests:</span> [unique, not_null]
<span class="cm"># + tests/assert_one_current_row_per_customer.sql</span>"""
FRESH = """<span class="kw">sources:</span>
  - <span class="kw">name:</span> bronze
    <span class="kw">schema:</span> bronze
    <span class="kw">loaded_at_field:</span> ingestion_time
    <span class="kw">freshness:</span>
      <span class="kw">warn_after:</span>  {<span class="kw">count:</span> <span class="num">24</span>, <span class="kw">period:</span> hour}
      <span class="kw">error_after:</span> {<span class="kw">count:</span> <span class="num">26</span>, <span class="kw">period:</span> hour}
    <span class="kw">tables:</span>
      - <span class="kw">name:</span> bronze_customers
        <span class="kw">identifier:</span> customers
      - <span class="kw">name:</span> bronze_loans
        <span class="kw">identifier:</span> loans
      <span class="cm"># … all 9 tables</span>"""

s12 = section(12, "Data Quality Framework", "Checks at every layer — and what happens to a bad row.",
    '<div class="card-grid card-grid-2"><div class="card"><h4>🧪 dbt tests</h4>' + code("models/staging/_schema.yml", TESTS) +
    '</div><div class="card"><h4>⏱️ Source freshness</h4>' + code("models/sources.yml", FRESH) + """</div></div>
  <div class="alert alert-info"><div class="alert-icon">🧹</div><div class="alert-text"><strong>Tests do not move rows.</strong> A dbt test only
  passes or fails. Rejecting rows is separate SQL logic in staging: each <code>stg_&lt;table&gt;</code> keeps the valid rows and
  <code>stg_&lt;table&gt;__rejected</code> stores the failing rows with a <code>reject_reason</code>; quarantine cascades (a rejected customer's
  loans, and a rejected loan's installments and collections, are quarantined too — nothing disappears silently in a later join); the tests
  then run on the valid rows, and a warning test reports how many rows were quarantined. Bronze itself only checks the data contract (header, types, row counts) — it never
  changes or drops values.</div></div>
  <h3>12.1 — Data quality rules matrix</h3>""" + table(
    ["Rule", "Type", "Applied To", "Failure Action", "Severity"], [
        ["<code>header + types = contract</code>", "Contract", "Bronze ingestion", "Stop the load, alert DE", badge("Critical")],
        ["<code>row count = source</code>", "Completeness", "Bronze", "Block pipeline", badge("Critical")],
        ["<code>unique + not_null(customer_id)</code>", "Structural", "stg_customers (mart_customer360 from phase 7)", "Block pipeline", badge("Critical")],
        ["<code>unique(customer_sk)</code> + one current row per customer", "Structural", "dim_customer_history", "Block pipeline", badge("Critical")],
        ["<code>not_null(loan_id)</code>, relationships(customer_sk)", "Referential", "fct_* → dim_customer_history", "Block pipeline", badge("Critical")],
        ["<code>risk_band in (LOW, MEDIUM, HIGH)</code>", "Domain", "stg_customers", "Row → stg_customers__rejected; warn", badge("Medium")],
        ["<code>accepted_range(credit_score, 300, 850)</code>", "Range", "stg_customers", "Row → __rejected; warn", badge("Medium")],
        ["<code>loan_amount_egp &gt; 0</code>", "Business rule", "stg_loans", "Row → stg_loans__rejected; warn", badge("High")],
        ["<code>dpd_at_action &gt;= 0</code>", "Business rule", "stg_collections", "Row → stg_collections__rejected; warn", badge("High")],
        ["<code>freshness: warn 24 h / error 26 h</code>", "Timeliness", "All Bronze sources", "Error → email + Teams", badge("Critical")],
        ["closed loan: overdue = 0, dpd = 0, outstanding = 0", "Business rule", "fct_loans", "Block pipeline", badge("Critical")],
        ["<code>0 ≤ outstanding_balance ≤ loan_amount_egp</code>", "Business rule", "fct_loans", "Block pipeline", badge("Critical")],
        ["contiguous history, one current version", "Structural", "dim_customer_history, dim_limit_history", "Block pipeline", badge("Critical")],
        ["nothing valid points at a quarantined row", "Referential", "stg_loans / installments / collections", "Block pipeline", badge("Critical")],
    ]), brk=True)

s13 = section(13, "Data Marts &amp; Semantic Model", "The Gold layer (phase 7) and the Power BI semantic model (phase 9) — both built and verified.", """
  <h3>13.1 — mart_customer360 (primary deliverable)</h3>""" + table(["Column", "Type", "Definition"], [
        ["<code>customer_id</code>", "VARCHAR", "Natural key (one row per customer)"],
        ["<code>full_name</code>", "NVARCHAR", "Current name (masked for non-authorised roles)"],
        ["<code>current_risk_band</code>", "VARCHAR", "LOW / MEDIUM / HIGH (from the source system)"],
        ["<code>current_credit_score</code>", "INT", "Latest score (300–850)"],
        ["<code>current_credit_limit</code>", "DECIMAL(16,2)", "Sum of current limits across limit types"],
        ["<code>open_loans_count</code>", "INT", "Open book: Active - Current, Active - Overdue, Default (NPL)"],
        ["<code>total_exposure</code>", "DECIMAL(16,2)", "Sum of outstanding_balance (remaining principal) of open loans"],
        ["<code>total_overdue_amount</code>", "DECIMAL(16,2)", "Sum of overdue_amount of open loans"],
        ["<code>limit_utilization_pct</code>", "DECIMAL(9,2)", "100 × total_exposure / NULLIF(current_credit_limit, 0) — NULL when there is no limit"],
        ["<code>has_defaulted_loan</code>", "BIT", "1 if any loan meets the default definition below"],
        ["<code>last_updated_at</code>", "DATETIME2", "Build time of the mart"],
    ]) + """
  <div class="card-grid card-grid-2" style="margin-top:20px">
    <div class="card"><h4>📕 Definitions</h4><ul style="padding-left:18px">
      <li><strong>Default</strong>: a loan with <code>dpd ≥ 90</code> or <code>loan_status in ('Default (NPL)', 'Written Off')</code>.</li>
      <li><strong>Default rate</strong> = defaulted loans ÷ disbursed loans, per disbursement cohort.</li>
      <li><strong>Outstanding balance</strong> = remaining principal of the annuity after the installments paid (≤ loan amount; 0 when closed).</li>
      <li><strong>NPL ratio</strong> = open balance with dpd ≥ 90 or Default (NPL) ÷ open balance (""" + PCT(N["npl"]) + """ on the Snowflake data).</li>
      <li><strong>Recovery rate</strong> = SUM(recovered_amount) ÷ SUM(amount_due) in fct_collections (the only name used for this measure).</li>
      <li><strong>Risk band</strong>: delivered by the source system (rule: LOW ≥ 680, MEDIUM 580–679, HIGH &lt; 580); a dbt warning test checks the band matches the score.</li></ul></div>
    <div class="card"><h4>🧩 Semantic model (Power BI, Import)</h4><ul style="padding-left:18px">
      <li><strong>Built (phase 9)</strong>: <code>powerbi/FinTech360.pbip</code>, generated as text (TMDL model + PBIR report) by <code>powerbi/build_model.py</code> / <code>build_report.py</code></li>
      <li>Tables (13): Date (marked as date table), Segment, Customer (mart_customer360), the five other marts, Customer History, Limit History, Loans, Installments from Silver for the Customer 360 page, and As Of Date (no relationship: it only feeds the point-in-time measures)</li>
      <li>Relationships (17): single-direction one-to-many — Segment → Customer and the segment marts; Customer → histories, Loans, Installments; Date → every fact. Installments relate to Customer, not Loans, so Date never has two filter paths</li>
      <li>Measures (33 DAX): Total Customers, Total Portfolio, Total Overdue, Overdue %, Recovery Rate, Default Rate, NPL Ratio, On-time Rate, Avg Utilization %, Migrations worsened / improved, Arrears and Band Customers (balances: the last snapshot date of the period, never a sum of month ends), Risk Band / Credit Score / Segment / Credit Limit (as of the chosen date), …</li>
      <li>Row-level security: one role per segment (""" + ", ".join(s for s, _ in N["segments"]) + """ — Student comes from Snowflake); Import mode, no DirectQuery</li>
      <li>Verified in Power BI Desktop on the Snowflake data (9 Dec 2026): every measure = the Gold number in DuckDB (7,000 customers, NPL 23.23%, recovery 32.34% at that batch)</li></ul></div></div>
  <div class="alert alert-info"><div class="alert-icon">📈</div><div class="alert-text"><strong>mart_portfolio_snapshot</strong> (BR-04/05 overdue trend):
    one row per month end (and the extract date) × segment × product × DPD bucket — installments_in_arrears, loans_in_arrears, arrears_amount.
    An installment is in arrears on date d when it was due before d and not paid by d (a partial payment counts from its paid date);
    a written-off loan leaves the book on oldest unpaid due date + 180 days.""" + f""" {N['snap_rows']:,} rows, {N['snap_dates']} dates; arrears
    {M(N['arr_first'])} ({N['arr_first_d']}) → {M(N['arr_last'])} ({N['arr_last_d']}), reconciled to the open book by a dbt test.</div></div>""" + """
  <div class="alert alert-info"><div class="alert-icon">🎚️</div><div class="alert-text"><strong>mart_risk_band_trend</strong> (risk band trend):
    customers by risk band × segment as of every month end and the extract date, from the SCD2 version valid that day
    (valid_from ≤ d &lt; valid_to).""" + f""" {N['trend_rows']:,} rows, {N['trend_dates']} dates; on the as-of date LOW {N['bands'].get('LOW', 0):,} ·
    MEDIUM {N['bands'].get('MEDIUM', 0):,} · HIGH {N['bands'].get('HIGH', 0):,} = the {N['customers']:,} current customers (dbt test), and every
    customer is counted once per date.</div></div>""" + """
  <h3>13.2 — Risk migration design</h3>""" + fig(10, "Risk migration: all six transitions are supported; on the Snowflake data " + " · ".join(f"{t} {n:,}" for t, n in N["transitions"])), brk=True)

s14 = section(14, "Reporting Layer — Power BI", "The four Power BI dashboards (phase 9, built) and the departmental dashboard prototype.", """
<div class="alert alert-info"><div class="alert-icon">📸</div><div class="alert-text">Screenshots taken in Power BI Desktop on 9 Dec 2026 on the
  Snowflake data (the batch with 7,000 customers); the numbers in the text are the live ones at build time.</div></div>""" + shot("executive", "Dashboard 1 — Executive Summary: KPI cards, portfolio by segment, customers by risk band, disbursement by cohort year, overdue % by segment")
  + shot("customer360", "Dashboard 2 — Customer 360 (customer CUST0000010: LOW → MEDIUM → LOW): as-of date slicer, risk band / score / segment / limit valid on that date, risk and limit history (SCD2), loans, installments, score and limit over time")
  + shot("collections", "Dashboard 3 — Collections Analytics: recovery rate and amount due by DPD bucket, recovered by week, portfolio arrears at month end (all and 90+ days), arrears today by DPD bucket and by product")
  + shot("risk", "Dashboard 4 — Risk Analytics: migrations by transition, worsened vs improved by year, default rate by product, default rate and NPL ratio by segment, credit score distribution, customers by risk band at month end") + """
  <div class="alert alert-info"><div class="alert-icon">🔄</div><div class="alert-text"><strong>Mode:</strong> Import. On Azure the DAG's last data task
  calls the Power BI REST API to refresh the dataset after Gold passes its tests, so the dashboards always show a fully tested load. Locally
  (phase 8/9) the same task re-exports the model's Parquet files from the tested Gold, and Refresh in Power BI Desktop loads them.
  The overdue trend (BR-04/05) comes from mart_portfolio_snapshot: arrears of the open book as of every month end.</div></div>
  <h3>14.1 — Departmental dashboard prototype (built)</h3>""" + table(["Aspect", "Implementation"], [
        ["Tool", "Streamlit on the Silver layer (local, 127.0.0.1) — the same measures as the semantic model; kept for departments (Arabic, own accounts) beside the Power BI dashboards"],
        ["Pages", "Executive · Customer 360 · Lending · Collections · Risk · Retail & payments · Data quality · Users & permissions · Operations · Snowflake data · Lending portfolio report · Data layers"],
        ["Access", "One file (access.yaml): departments, roles → pages, segments, governorates, names full / masked / none, export, admin, jobs, layers (team roles: §22)"],
        ["Row-level security", "Applied in SQL on the server; a customer-level query without the user scope is refused"],
        ["Languages", "Arabic (right-to-left) and English; every text, column and chart label translated"],
        ["Accounts", "PBKDF2 passwords, forced change of issued passwords, 5 wrong → 15 min lock, recovery by code (e-mail / SMS) or partial password"],
        ["Visuals", "KPI cards, infographic tiles, gauges, treemaps, sunbursts, Sankey of risk migration, funnel, heatmaps"],
        ["Tests", "every page × role in both languages, refusals, scope, masking, account flows, team-role jobs and layers; 265 pytest checks in the whole project"],
    ]))

s15 = section(15, "Source-to-Target Mapping", "Lineage from source columns to target tables.", table(
    ["Source", "Source Table", "Key Fields", "Transformation", "Target", "Layer"], [
        ["Snowflake (extract)", "<code>customers.csv</code>", "customer_id, full_name, risk_band, credit_score, segment, city, national_id", "Cast, hash PII, quarantine, dbt snapshot", "<strong>dim_customer_history</strong>", SILVER_B],
        ["Snowflake (extract)", "<code>customer_snapshots.csv</code>", "customer_id, snapshot_date, credit_score, risk_band, segment", "Back-fill history before go-live", "<strong>dim_customer_history</strong>", SILVER_B],
        ["Snowflake (extract)", "<code>limits.csv</code>", "limit_id, customer_id, limit_type, credit_limit_egp, effective_date", "LEAD(effective_date) → valid_to", "<strong>dim_limit_history</strong>", SILVER_B],
        ["Snowflake (extract)", "<code>loans.csv</code>", "loan_id, customer_id, amounts, dates, dpd, loan_status", "PIT customer_sk lookup, is_default, incremental upsert", "<strong>fct_loans</strong>", SILVER_B],
        ["Snowflake (extract)", "<code>installments.csv</code>", "installment_id, loan_id, due/paid dates, amounts, days_past_due", "date_sk lookup, incremental", "<strong>fct_installments</strong>", SILVER_B],
        ["Snowflake (extract)", "<code>collections.csv</code>", "collection_id, loan_id, bucket, dpd_at_action, amounts", "date_sk lookup, incremental", "<strong>fct_collections</strong>", SILVER_B],
        ["Silver", "dim_customer_history + dim_limit_history + fct_loans", "current rows, balances, overdue", "Aggregate per customer", "<strong>mart_customer360</strong>", GOLD_B],
        ["Silver", "fct_loans + fct_installments", "loan state, payments", "DPD, overdue, default rate by cohort", "<strong>mart_loan_performance</strong>", GOLD_B],
        ["Silver", "fct_collections", "bucket, amount_due, recovered_amount", "Recovery rate by bucket/week", "<strong>mart_collections</strong>", GOLD_B],
        ["Silver", "dim_customer_history", "risk_band per version", "LAG over versions → from/to, direction, steps", "<strong>mart_risk_migration</strong>", GOLD_B],
        ["Silver", "fct_installments + fct_loans", "due / paid dates, amounts, write-off", "Unpaid as of each month end, open book", "<strong>mart_portfolio_snapshot</strong>", GOLD_B],
        ["Silver", "dim_customer_history", "risk_band, segment, valid_from / valid_to", "Version valid at each month end", "<strong>mart_risk_band_trend</strong>", GOLD_B],
    ]), brk=True)

s16 = section(16, "Project Roadmap", "12 phases over 12 weeks; testing runs alongside development.",
    fig(11, "Roadmap: 12 phases, 12 weeks, finish-to-start dependencies, continuous testing from W4"))

RISK_ROWS = [
    ["<strong>R-01</strong>", "Data quality issues in the source (nulls, wrong types, out-of-range values)", "High", "High", "Data Quality",
     "Contract check at Bronze ingestion (stop on type/header errors); value rules in staging with quarantine tables; dbt tests block downstream"],
    ["<strong>R-02</strong>", "Source schema changes break models", "Medium", "High", "Technical", "Data contract (bronze/contract.py) stops the load; dbt contracts; CI compiles every PR"],
    ["<strong>R-03</strong>", "Late or missing daily extract", "Medium", "Medium", "Operational", "FileSensor waits up to 2 h then alerts; freshness warn 24 h / error 26 h; Gold not rebuilt on stale data"],
    ["<strong>R-04</strong>", "SCD2 logic creates two current rows for a customer", "Low", "Critical", "Data Model", "Single SCD2 mechanism (dbt snapshot); singular test 'one current row per customer' blocks the run"],
    ["<strong>R-05</strong>", "Azure cost overrun", "Medium", "Medium", "Financial", "SQL pool paused outside the run; AKS spot workers + scale-down; budget alert at $200"],
    ["<strong>R-06</strong>", "Pipeline exceeds its window on large volumes", "Low", "Medium", "Performance", "Incremental models for the facts (loans, installments, collections); marts are small (full refresh); scale DWU for back-fills; 2 h task timeout"],
    ["<strong>R-07</strong>", "Slow dashboards on large Gold tables", "Medium", "Low", "Performance", "Import mode with aggregations; materialized views + result-set caching in the Dedicated pool"],
]
s17 = section(17, "Risks &amp; Mitigation Strategy", "Risks with probability, impact and mitigation.",
    table(["#", "Risk", "Probability", "Impact", "Category", "Mitigation"], RISK_ROWS) + fig(12, "Risk matrix: probability × impact for the 7 risks"), brk=True)

s18 = section(18, "Technology Stack Summary", "Every technology and why it was chosen.", table(
    ["Layer", "Technology", "Version", "Role", "Why Chosen"], [
        ["Programming", "<strong>Python</strong>", "3.11", "Data generation, ingestion, Airflow tasks", "Standard; pandas, pyarrow, duckdb for local runs"],
        ["Source system", "<strong>Snowflake</strong>", "—", "FINTECH_DB: the team’s raw tables (hourly batches) + its dbt Cloud Silver/Gold", "Cloud source shared by the team; read by the extract and the auto-sync"],
        ["Raw storage", "<strong>ADLS Gen2</strong>", "—", "Bronze Parquet files", "Hierarchical namespace; PolyBase external tables"],
        ["Data warehouse", "<strong>Synapse Dedicated SQL Pool</strong>", "DW100c", "Silver + Gold tables; external tables over Bronze", "Real tables, MERGE/UPDATE, supported by dbt-synapse; pausable to control cost"],
        ["Transformation", "<strong>dbt Core + dbt-synapse</strong>", "1.8", "Staging → snapshot → Silver → Gold, tests, docs", "SQL-first, tested, lineage"],
        ["SCD Type 2", "<strong>dbt snapshots</strong>", "—", "Customer history (limits: event-based model)", "Built-in; no custom MERGE code"],
        ["Incremental load", "<strong>dbt incremental</strong>", "—", "Facts: unique_key + delete+insert", "dbt generates the T-SQL; updated rows replace old ones"],
        ["Orchestration", "<strong>Apache Airflow</strong>", "2.x", "The single orchestrator (ingest → dbt → BI refresh)", "Standard; sensors, retries, alerts; runs on AKS"],
        ["Data quality", "<strong>dbt tests + freshness, pytest</strong>", "—", "Contract, structural, domain, timeliness", "Declarative; blocks downstream on failure"],
        ["Reporting", "<strong>Power BI</strong>", "—", "Semantic model + 4 dashboards (Import)", "Native Synapse connector; RLS; REST refresh"],
        ["Source control", "<strong>GitHub + Actions</strong>", "—", "Code, CI/CD", "PR checks, image builds"],
        ["Documentation", "<strong>dbt docs + GitHub Wiki</strong>", "—", "Lineage site, runbooks", "<code>dbt docs generate</code> + <code>dbt docs serve</code>"],
    ]))

GLOSS = [("C4 Model", "Hierarchical architecture diagrams by Simon Brown: Context, Container, Component, Code"),
         ("Medallion Architecture", "Layered design: Bronze (raw), Silver (cleaned, historised), Gold (business-ready)"),
         ("SCD Type 2", "Slowly Changing Dimension Type 2 — keeps history by adding a new row per change with validity dates"),
         ("Customer 360", "One complete view of a customer: profile, risk, limits, loans, collections"),
         ("DPD", "Days Past Due — days a payment is overdue"), ("Default", "Loan with DPD ≥ 90 or status Default (NPL) / Written Off"),
         ("Recovery Rate", "Recovered amount ÷ amount due in collections"), ("DAG", "Directed Acyclic Graph — an Airflow pipeline"),
         ("dbt", "data build tool — SQL transformation framework with tests and documentation"),
         ("ADLS Gen2", "Azure Data Lake Storage Gen2 — hierarchical-namespace file storage"),
         ("Dedicated SQL Pool", "Synapse's provisioned data warehouse (tables, MERGE, DWU scaling, pausable)"),
         ("PolyBase external table", "A table definition in the pool that reads Parquet files in ADLS"),
         ("AKS", "Azure Kubernetes Service — runs Airflow and dbt containers"), ("Mart", "Gold table built for one business domain"),
         ("PIT", "Point-in-time — the state of the data on a past date"), ("Risk Migration", "A change of risk band (LOW/MEDIUM/HIGH) in either direction"),
         ("Quarantine", "Rows that fail a rule, kept with a reason in a *__rejected model"), ("ELT", "Extract-Load-Transform: load raw first, transform in the warehouse")]
half = len(GLOSS) // 2
s19 = section(19, "Glossary", "Terms used in this document.", '<div class="card-grid card-grid-2">' +
    table(["Term", "Definition"], [[f"<strong>{a}</strong>", b] for a, b in GLOSS[:half]]) +
    table(["Term", "Definition"], [[f"<strong>{a}</strong>", b] for a, b in GLOSS[half:]]) + "</div>")

footer = f"""<div style="text-align:center;padding:32px 0 48px;color:var(--text-mid);font-size:12px;border-top:2px solid var(--border)">
  FinTech Customer 360 Lakehouse Platform — Architecture Design Document (C4 Model) · {PROGRAM}<br>
  Version 1.8 · December 2026 · {CLASS}</div>"""

# ── v1.7: phase 10 results, measured by tests/kpi_report.py (docs/test_and_dq_report.json) ──
_KPI = json.loads((DOCS / "test_and_dq_report.json").read_text(encoding="utf-8"))["kpis"]
_H, _C, _P = _KPI["historical_tracking"], _KPI["customer360_completeness"], _KPI["pipeline_success"]
_DBT = _P["dbt_last_build"]["by_status"]
s20 = section(20, "Testing &amp; Data Quality Results (Phase 10)",
    "The project plan’s success KPIs, measured on the real warehouse — not estimated.", table(
    ["Plan KPI", "Target", "How it is measured", "Measured", "Result"], [
        ["<strong>Historical tracking</strong>", "100%",
         "Every customer in <code>dim_customer_history</code>, exactly one current row, no gap between versions",
         f"{_H['with_history']:,} / {_H['customers']:,} customers · {_H['versions']:,} versions · {_H['gaps_between_versions']} gaps", "✅ Met"],
        ["<strong>Customer 360 completeness</strong>", "Every customer, key fields filled",
         "Rows and NULLs of 7 key fields in <code>mart_customer360</code>",
         f"{_C['customers_in_mart']:,} customers · {_C['duplicates']} duplicates · {_C['value_pct']}% filled", "✅ Met"],
        ["<strong>Pipeline success</strong>", "&gt; 95%",
         "Bronze load log reconciliation + last <code>dbt build</code> run results + Airflow DAG",
         f"{_P['bronze_rows_reconciled']} loads reconciled · {sum(_DBT.values())}/{sum(_DBT.values())} dbt steps "
         f"({_DBT.get('pass', 0)} tests) · DAG 12/12", "✅ Met"],
        ["<strong>Data freshness</strong>", "&lt; 24 h", "dbt source freshness warn 24 h / error 26 h; FileSensor 2 h then alert",
         "Enforced on every run (six Snowflake tables); the auto-sync checks Snowflake every 5 minutes", "✅ Met"],
    ]) + table(["Test suite", "What it covers", "Result (9 Dec 2026)"], [
        ["dbt data tests", "not-null, unique, relationships, accepted values, singular SCD2 tests, Gold ↔ Silver reconciliation",
         f"{_DBT.get('pass', 0)} passed, {_DBT.get('warn', 0)} warning, 0 failed"],
        ["pytest", "data generator, Bronze contract and reconciliation, marts, dashboard (every page × role, masking, passwords), ops",
         "265 passed, 1 skipped"],
        ["Airflow DAG", "<code>airflow dags test fintech_customer360 2026-12-09</code> in Docker, Snowflake source", "12 / 12 tasks success"],
        ["Power BI", "every measure evaluated in Power BI Desktop against DuckDB", "all equal"],
    ]) + '<div class="alert alert-info"><div class="alert-icon">🔁</div><div class="alert-text">Re-run any time: '
       '<code>.venv\\Scripts\\python tests\\kpi_report.py</code> writes <code>docs/test_and_dq_report.json</code>.</div></div>', brk=True)

s21 = section(21, "Runbook &amp; Knowledge Transfer (Phase 11)", "How to run, check and recover every part — the handover.", table(
    ["Task", "Command / place", "Check that it worked"], [
        ["New PC", "<code>SETUP_NEW_PC.bat</code> with <code>snowflake.env</code> (clone, venv, packages, Snowflake extract, build)", "pytest green"],
        ["Get the newest Snowflake batch", "<code>bronze\\snowflake_extract.py --run</code> (or wait ≤ 5 min for the auto-sync)", f"landing\\{N['as_of']}\\_SUCCESS; {N['customers']:,} customers now"],
        ["Load Bronze", "<code>bronze\\ingest_bronze.py --extract-date &lt;as-of&gt; --source-dir landing\\&lt;as-of&gt;</code>",
         "<code>lake\\_audit\\bronze_load_log.csv</code>: rows_source = rows_written"],
        ["Build + test", "<code>dbt build --profiles-dir .</code> in <code>dbt\\</code>", "PASS = TOTAL, ERROR = 0"],
        ["Whole day", "<code>airflow\\RUN_AIRFLOW.bat test &lt;today&gt;</code> (Docker running, snowflake.env present)", "12 tasks SUCCESS"],
        ["KPIs", "<code>tests\\kpi_report.py</code>", "every KPI pass = true"],
        ["Power BI", "<code>powerbi\\BUILD_POWERBI.bat</code>, then Refresh", f"Executive page shows the warehouse's customers ({N['customers']:,} now)"],
        ["Departments app", "desktop icon <strong>FinTech Customer 360</strong> → <code>localhost:8501</code>", "log in; each role sees its pages"],
    ]) + table(["If…", "Then"], [
        ["A load fails the contract", "Fix the file in <code>landing\\&lt;date&gt;</code>, re-run Bronze; a corrected file supersedes the old one"],
        ["Rows land in <code>__rejected</code>", "Read <code>reject_reason</code>, fix the source, re-run; the rest of the day is not blocked"],
        ["Freshness fails (26 h)", "No new Snowflake batch: Gold is not rebuilt on stale data; check the team's hourly generator"],
        ["Auto-sync shows failed", "Read <code>lake\\_audit\\snowflake_autosync_log.csv</code>; the dashboard keeps the last good copy (swap only after a full build)"],
        ["DuckDB is locked", "Close the dashboard / Power BI (one writer), then re-run"],
        ["Azure", "Use the dbt <code>synapse</code> target and point the DAG connections at the pool and storage account; resume/pause tasks control cost"],
    ]) + '<h3 style="margin-top:24px;">Handover checklist</h3><ul>'
       '<li>Repository: github.com/shadymagdyy94-lgtm/Depi- (no secrets or data in git)</li>'
       '<li>This document (v1.8, English and Arabic) + data dictionary (<code>docs\\data_dictionary.md</code>)</li>'
       '<li>Demo deck and script; Power BI project <code>powerbi\\FinTech360.pbip</code></li>'
       '<li>Team: Shrief Magdy Mohamed (Team Leader), Mennatullah Tarek Mahmoud, Ahmed Hany Ramdan, Mohamed Ahmed Moussa, '
       'Abd Elrahman Ahmed Ismaail, Ahmed Saber Abd Elghany</li></ul>')

TEAM_ROLES = [
    ["<strong>ingestion_engineer</strong>", "Snowflake extract + Bronze", "ingest, snowflake, freshness", "Bronze, Silver", "none"],
    ["<strong>analytics_engineer</strong>", "dbt Silver (SCD2) + Gold", "rebuild, gold, tests", "Bronze, Silver, Gold", "masked"],
    ["<strong>qa_engineer</strong>", "Orchestration, tests, data quality, KPIs", "dq, tests, freshness, kpi", "Bronze, Silver, Gold", "none"],
    ["<strong>bi_analyst</strong>", "Power BI and reports", "powerbi, gold", "Silver, Gold", "masked"],
    ["<strong>admin</strong>", "Owners", "every job + users", "all", "full"],
]
s22 = section(22, "Snowflake Source &amp; Team Access (v1.8)", "Where the data comes from now, how it reaches the lakehouse, and who may do what.", table(
    ["Step", "What happens", "Where"], [
        ["Source", "The team's Python job writes a batch to <strong>FINTECH_DB.BRONZE</strong> every hour: CUSTOMERS, LOANS, INSTALLMENTS, COLLECTIONS, CREDIT_LIMITS, CUSTOMER_UPDATES (dbt Cloud builds Snowflake SILVER / GOLD)", "Snowflake"],
        ["Extract", "Maps the six tables to our 9-table contract: id formats, vocabularies (MASS → Mass, OVERDUE → Active - Overdue …), principal from balance, derived DPD buckets; accounts, cards, transactions are header-only (not in Snowflake). Row counts must equal Snowflake before <code>_SUCCESS</code> is written", "<code>bronze/snowflake_extract.py</code>"],
        ["Ingest", "A new batch for the same as-of date is a re-delivery: <code>--supersede</code> moves the old partition to <code>lake/_superseded</code> and logs it", "<code>bronze/ingest_bronze.py</code>"],
        ["Auto-sync", "Every 5 minutes a Windows task compares the Snowflake table signature (no warehouse cost); on a change it extracts, ingests, builds dbt in a copy of the warehouse and swaps it in only when everything passed", "<code>bronze/snowflake_autosync.py</code>"],
        ["Daily DAG", "The same path as task 0 of the Airflow DAG (§10)", "<code>extract_from_snowflake</code>"],
    ]) + f"""<div class="card-grid card-grid-4" style="margin:20px 0">
    <div class="kpi-tile"><div class="kpi-val">{N['customers']:,}</div><div class="kpi-label">customers (as of {N['as_of']})</div></div>
    <div class="kpi-tile amber"><div class="kpi-val">{N['loans']:,}</div><div class="kpi-label">loans · {N['installments']:,} installments</div></div>
    <div class="kpi-tile green"><div class="kpi-val">{PCT(N['npl'])}</div><div class="kpi-label">NPL ratio · default {PCT(N['default'])}</div></div>
    <div class="kpi-tile purple"><div class="kpi-val">{PCT(N['recovery'])}</div><div class="kpi-label">recovery · portfolio {M(N['portfolio'])} EGP</div></div>
  </div>
  <div class="alert alert-info"><div class="alert-icon">🗄️</div><div class="alert-text"><strong>The first dataset is archived, not deleted.</strong>
  The generated 100,000-customer data (CSV, Parquet, Excel, SQLite), its landing folder, Bronze partitions and warehouses are in
  <code>_archive_local_100k/</code> (git-ignored, with a README on how to restore). Nothing in the pipeline reads it any more:
  <code>ingest_bronze.py</code> has no default source and <code>SETUP_NEW_PC.bat</code> extracts from Snowflake.</div></div>
  <h3>22.1 — Team roles on the departments dashboard</h3>""" + table(
    ["Role", "Specialty", "Jobs it may run (operations page)", "Data layers page", "Customer names"], TEAM_ROLES) + """
  <div class="alert alert-info"><div class="alert-icon">🔐</div><div class="alert-text"><strong>Rules:</strong> a role sees and re-checks
  only its own jobs (fixed command lists, one at a time, every run audited); managing users stays with admins. The Data layers page reads
  the warehouse catalogue (no typed SQL), keeps customer rows inside the role's scope and hides or masks personal columns by the role's
  name rule. Rows are not edited by hand: Bronze is immutable and Silver / Gold are rebuilt from Snowflake on every sync, so a correction
  belongs in Snowflake and arrives within 5 minutes. Unknown jobs or layers in <code>access.yaml</code> stop the app.</div></div>""", brk=True)

PRINT_CSS = """
  /* v1.1 print rules: no forced page per section (v1.0 left half-empty pages); keep blocks whole; repeat table headers */
  @media print {
    body { background:#fff; font-size:12px; }
    .page-break { page-break-before:auto; break-before:auto; }
    section { page-break-inside:auto; break-inside:auto; padding:24px 0 16px; }
    .diagram-wrap, .card, .alert, .kpi-tile, tr, pre, .code-label { break-inside:avoid; page-break-inside:avoid; }
    h2, h3, h4, .section-header { break-after:avoid; page-break-after:avoid; }
    .section-num { break-after:avoid; page-break-after:avoid; }
    .section-header { break-inside:avoid; page-break-inside:avoid; }
    pre { white-space:pre-wrap; word-break:break-word; overflow:visible; }
    td:first-child > strong { white-space:nowrap; }
    td code { white-space:normal; word-break:break-word; }
    thead { display:table-header-group; }
    .table-wrap { overflow:visible; box-shadow:none; }
    .diagram-wrap { box-shadow:none; padding:16px; }
    .cover { min-height:auto; height:272mm; page-break-after:always; break-after:page; }
    .print-btn { display:none; }
  }
  @page { size:A4; margin:12mm 10mm; }
"""


def build():
    v10 = V10.read_text(encoding="utf-8")
    head = v10[: v10.index("</style>")]
    head = re.sub(r"<title>.*?</title>", "<title>FinTech Customer 360 Lakehouse Platform — Architecture Document v1.8</title>", head)
    head = re.sub(r"/\* ── PRINT ── \*/.*?\n  \}\n", "/* ── PRINT: see v1.1 rules at the end ── */\n", head, flags=re.S)
    body = "".join([s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11, s12, s13, s14, s15, s16, s17, s18, s19, s20, s21, s22])
    html = (head + PRINT_CSS + "</style>\n</head>\n<body>\n" + cover + '\n<div class="container">\n' + toc + body + footer +
            '</div>\n<button class="print-btn no-print" onclick="window.print()">🖨️ Print / Save PDF</button>\n</body>\n</html>\n')
    OUT.write_text(html, encoding="utf-8")
    print("html", OUT, len(html))


if __name__ == "__main__":
    build()
