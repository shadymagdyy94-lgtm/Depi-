"""The 12 diagrams of the architecture document v1.4 (v1.1 review fixes + audit of 2026-11-29 + phases 8-9 local)."""
from svg import AMBER, BLUE, BRONZE, GOLD, GRAY, GREEN, MID, NAVY, PURPLE, RED, SILVER, SKY, TEXT, Svg

DATA, CTRL = BLUE, PURPLE           # solid blue = data flow, dashed purple = control / orchestration


def legend(s, x, y):
    s.arrow(x, y, x + 40, y, color=DATA).text(x + 48, y + 4, "data flow", size=11, color=MID, anchor="start")
    s.arrow(x + 130, y, x + 170, y, color=CTRL, dash=True)
    s.text(x + 178, y + 4, "control / trigger", size=11, color=MID, anchor="start")


def fig1_context():
    s = Svg(1000, 600)
    s.text(500, 28, "SYSTEM CONTEXT — C4 Level 1", size=15, color=NAVY, weight=700)
    s.box(330, 220, 340, 150, "FinTech Customer 360", ["Lakehouse Platform on Microsoft Azure", "Customer 360 view, risk history,",
          "loan, installment & collections analytics", "daily batch (T+1)"], tag="[Software System]", stroke=BLUE, fill="#EFF6FF")
    people = [(40, 70, "Business Analyst", ["Executive & KPI dashboards"]), (40, 420, "Risk Manager", ["Risk migration, score trends"]),
              (760, 70, "Collections Team", ["DPD buckets, recovery rate"]), (760, 420, "Data Engineer", ["Builds & runs pipelines,", "dbt models, tests"])]
    for x, y, t, l in people:
        s.box(x, y, 200, 90, t, l, tag="[Person]", stroke=NAVY, fill="#F8FAFC")
    s.arrow(240, 160, 330, 240, "uses dashboards (Power BI)", color=MID, lx=250, ly=200)
    s.arrow(240, 450, 330, 350, "uses risk dashboards", color=MID, lx=250, ly=420)
    s.arrow(760, 160, 670, 240, "uses collections views", color=MID, lx=760, ly=200)
    s.arrow(760, 450, 670, 350, "develops & operates", color=MID, lx=760, ly=420)
    s.box(40, 255, 230, 85, "Snowflake FINTECH_DB", ["the source system (cloud)", "team-loaded, new batch hourly"],
          tag="[External System]", stroke=SILVER, fill="#F3F4F6", dash=True)
    s.arrow(270, 297, 330, 297, color=DATA)
    s.text(300, 288, "daily", size=10, color=DATA, italic=True)
    s.text(300, 318, "extract", size=10, color=DATA, italic=True)
    s.box(730, 255, 230, 85, "Microsoft Power BI Service", ["4 dashboards, Import mode", "semantic model on Gold"],
          tag="[External System]", stroke=SILVER, fill="#F3F4F6", dash=True)
    s.arrow(670, 297, 730, 297, color=DATA)
    s.text(700, 288, "Gold", size=10, color=DATA, italic=True)
    s.box(400, 470, 200, 75, "GitHub", ["code, CI/CD (Actions)"], tag="[External System]", stroke=SILVER, fill="#F3F4F6", dash=True)
    s.arrow(500, 470, 500, 372, "deploys dbt / DAGs", color=CTRL, dash=True, lx=500, ly=430)
    legend(s, 360, 580)
    return s.render(1000)


def fig2_container():
    s = Svg(1100, 790)
    s.text(550, 26, "CONTAINER DIAGRAM — C4 Level 2", size=15, color=NAVY, weight=700)
    # outside Azure
    s.rect(20, 60, 210, 600, fill="#F9FAFB", stroke=SILVER, dash=True)
    s.text(125, 82, "Outside Azure (local / source side)", size=11, color=MID, weight=600)
    s.box(35, 100, 180, 100, "Team generator", ["Python job (hourly)", "writes new batches", "into Snowflake"], tag="[Script]", stroke=SILVER)
    s.box(35, 250, 180, 110, "Snowflake FINTECH_DB", ["BRONZE: 6 raw tables", "= source of truth", "(SILVER/GOLD: dbt Cloud)"],
          tag="[Database]", stroke=SILVER)
    s.box(35, 410, 180, 100, "Snowflake Extract", ["snowflake_extract.py", "landing/<as-of>/ + _SUCCESS", "9 CSV, our contract"], tag="[File drop]", stroke=SILVER)
    s.arrow(125, 200, 125, 250, color=DATA)
    s.arrow(125, 360, 125, 410, "extract", color=DATA, lx=160, ly=390)
    # Azure boundary
    s.rect(250, 60, 830, 680, fill="#F0F7FF", stroke=BLUE, dash=True)
    s.text(265, 80, "Microsoft Azure — rg-fintech-customer360-dev", size=12, color=BLUE, weight=700, anchor="start")
    s.box(280, 100, 250, 120, "Apache Airflow", ["scheduler + workers on AKS", "runs the daily DAG (02:00)", "sensors, retries, alerts"],
          tag="[Container: AKS]", stroke=PURPLE, fill="#F5F3FF")
    s.box(280, 400, 250, 110, "Ingestion Task", ["ingest_bronze.py (Airflow task)", "contract check, Parquet,", "audit columns, no overwrite"],
          tag="[Python job on AKS]", stroke=BRONZE, fill="#FFF7ED")
    s.box(280, 580, 250, 120, "ADLS Gen2 — container bronze", ["🥉 Bronze: raw Parquet", "<table>/extract_date=YYYY-MM-DD", "immutable, audit columns"],
          tag="[Storage]", stroke=BRONZE, fill="#FFF7ED")
    s.box(600, 100, 230, 120, "dbt Core", ["staging → snapshots → Silver", "→ Gold, tests, docs", "adapter: dbt-synapse"],
          tag="[Container: AKS pod]", stroke=NAVY)
    # synapse dedicated
    s.rect(580, 290, 470, 410, fill="#FFFFFF", stroke=NAVY, sw=2)
    s.text(815, 312, "Azure Synapse — Dedicated SQL Pool (DW100c)", size=13, color=NAVY, weight=700)
    s.text(815, 330, "[Container: Data Warehouse] — paused outside the daily run", size=10, color=MID, italic=True)
    s.box(600, 350, 430, 80, "schema bronze — external tables", ["PolyBase over ADLS Parquet (read only)"], stroke=BRONZE, fill="#FFF7ED")
    s.box(600, 450, 430, 100, "schema silver — tables", ["stg views, customer_history_snapshot (SCD2)", "dim_customer_history, dim_limit_history, dim_date",
          "fct_loans, fct_installments, fct_collections"], stroke=SILVER, fill="#F3F4F6")
    s.box(600, 570, 430, 110, "schema gold — tables", ["mart_customer360, mart_loan_performance", "mart_collections, mart_risk_migration",
          "materialized views + result-set cache"], stroke=GOLD, fill="#FFFBEB")
    s.box(870, 100, 190, 120, "Power BI Service", ["semantic model, Import", "4 dashboards", "refresh via REST API"], tag="[External]", stroke=AMBER, fill="#FFFBEB")
    # data flows
    s.arrow(215, 460, 280, 455, "read CSV", color=DATA, lx=247, ly=445)
    s.arrow(405, 510, 405, 580, "write Parquet", color=DATA, lx=450, ly=548)
    s.arrow(530, 640, 600, 390, "external tables read", color=DATA, lx=545, ly=520)
    s.arrow(715, 220, 715, 290, "SQL (build models)", color=DATA, lx=770, ly=258)
    s.arrow(1030, 625, 1060, 625, color=DATA)
    s.path("M1060 625 L1060 260 L965 260 L965 222", color=DATA, label="Import (gold)", lx=1010, ly=250)
    # control
    s.arrow(405, 220, 405, 400, "triggers", color=CTRL, dash=True, lx=440, ly=300)
    s.arrow(530, 150, 600, 150, "runs dbt", color=CTRL, dash=True, lx=565, ly=140)
    s.path("M530 190 L560 190 L560 300 L580 300", color=CTRL, dash=True, label="resume / pause", lx=620, ly=250)
    s.path("M500 100 L500 92 L965 92 L965 100", color=CTRL, dash=True, label="dataset refresh", lx=760, ly=96)
    s.box(280, 250, 120, 55, "Key Vault", ["secrets"], stroke=SILVER)
    s.box(410, 250, 120, 55, "Azure Monitor", ["logs, alerts"], stroke=SILVER)
    s.text(665, 732, "GitHub Actions (outside) builds the dbt/Airflow images → Azure Container Registry → AKS", size=11, color=MID, italic=True)
    legend(s, 30, 770)
    return s.render(1100)


def fig3_dbt():
    s = Svg(1000, 420)
    s.text(500, 26, "dbt Transformation Engine — components [C4 Level 3]", size=15, color=NAVY, weight=700)
    comps = [
        (20, "Sources", ["models/sources.yml", "9 bronze external tables", "freshness: warn 24h,", "error 26h"], BRONZE, "#FFF7ED"),
        (215, "Staging", ["models/staging/", "stg_* views: rename, cast,", "hash PII, split valid /", "stg_*__rejected (quarantine)"], SILVER, "#F3F4F6"),
        (410, "Snapshots", ["snapshots/", "customer_history_snapshot", "strategy=check on", "full_name, risk_band,", "credit_score, segment"], NAVY, "#EFF6FF"),
        (605, "Silver models", ["models/silver/", "dim_customer_history", "dim_limit_history, dim_date", "fct_loans, fct_installments,", "fct_collections (incremental)"], SILVER, "#F3F4F6"),
        (800, "Gold marts", ["models/marts/", "mart_customer360", "mart_loan_performance", "mart_collections", "mart_risk_migration"], GOLD, "#FFFBEB"),
    ]
    for x, t, l, c, f in comps:
        s.box(x, 70, 180, 140, t, l, stroke=c, fill=f, head=c)
    for x in (200, 395, 590, 785):
        s.arrow(x, 140, x + 15, 140, color=DATA)
    side = [(120, "Seeds", ["dim_date (2021-2046)", "risk band rules"]), (340, "Macros", ["hash_pii(), pit_lookup()", "safe_divide()"]),
            (560, "Tests", ["generic + dbt_utils +", "singular (1 current row)"]), (780, "Exposures", ["Power BI dashboards", "(lineage to reports)"])]
    for x, t, l in side:
        s.box(x, 250, 190, 80, t, l, stroke=MID, fill="#fff")
    s.text(500, 375, "Run order inside the DAG: dbt build --select staging → dbt snapshot → dbt build --select silver → dbt build --select marts",
           size=12, color=NAVY, weight=600)
    s.text(500, 397, "(dbt build = run + test per model, so a failing test stops everything downstream of it)", size=11, color=MID, italic=True)
    return s.render(1000)


def fig4_dag():
    s = Svg(1000, 330)
    s.text(500, 26, "DAG fintech_customer360 — daily 02:00, SLA: Gold ready by 06:00", size=15, color=NAVY, weight=700)
    tasks = [("extract_from_snowflake", "Snowflake → landing"), ("wait_for_extract", "_SUCCESS sensor, ≤2h"), ("ingest_bronze", "Python, ~1 min"), ("bronze_contract_checks", "pytest, ~1 min"),
             ("resume_sql_pool", "Azure API, ~5 min"), ("dbt_source_freshness", "dbt, <1 min"), ("dbt_build_staging", "run + test, ~5 min"),
             ("dbt_snapshot", "SCD2, ~5 min"), ("dbt_build_silver", "run + test, ~15 min"), ("dbt_build_gold", "run + test, ~10 min"),
             ("refresh_powerbi", "REST API, ~10 min"), ("pause_sql_pool", "Azure API, trigger_rule=all_done")]
    w, h = 170, 62
    pos = []
    for i, (t, d) in enumerate(tasks):
        row = 0 if i < 6 else 1
        col = i if i < 6 else i - 6
        x = 15 + col * 163
        y = 70 if row == 0 else 200
        pos.append((x, y))
        c = BRONZE if t == "extract_from_snowflake" else PURPLE if t in ("wait_for_extract", "resume_sql_pool", "pause_sql_pool", "refresh_powerbi") else (BRONZE if "bronze" in t else NAVY)
        s.rect(x, y, w - 18, h, fill="#fff", stroke=c, sw=2)
        s.text(x + (w - 18) / 2, y + 26, t, size=11, color=NAVY, weight=700)
        s.text(x + (w - 18) / 2, y + 45, d, size=10, color=MID)
    for i in range(len(tasks) - 1):
        (x1, y1), (x2, y2) = pos[i], pos[i + 1]
        if i == 5:
            s.path(f"M{x1 + 76} {y1 + h} L{x1 + 76} 165 L{x2 + 76} 165 L{x2 + 76} {y2}", color=DATA)
        else:
            s.arrow(x1 + w - 18, y1 + h / 2, x2, y2 + h / 2, color=DATA)
    s.text(500, 300, "Staging must run before the snapshot (the snapshot selects from ref('stg_customers')). On any failure: retry ×2, "
           "then email + Teams alert; pause_sql_pool always runs.", size=11, color=MID, italic=True)
    return s.render(1000)


def fig5_medallion():
    s = Svg(1000, 295)
    cols = [(20, 150, "SOURCE", "#F3F4F6", SILVER, ["Snowflake", "FINTECH_DB", "extract to CSV", "9-table contract"]),
            (200, 210, "🥉 BRONZE", "#FFF7ED", BRONZE, ["ADLS Gen2, Parquet", "partition extract_date", "+ ingestion_time", "+ source_file, batch_id",
             "zero transformation", "immutable, replayable"]),
            (440, 230, "🥈 SILVER", "#F3F4F6", SILVER, ["Synapse Dedicated Pool", "stg_* (clean, PII hashed)", "customer_history_snapshot",
             "dim_customer_history (SCD2)", "dim_limit_history (SCD2)", "dim_date", "fct_loans / installments /", "collections"]),
            (700, 170, "🥇 GOLD", "#FFFBEB", GOLD, ["Synapse Dedicated Pool", "mart_customer360", "mart_loan_performance", "mart_collections", "mart_risk_migration"]),
            (900, 85, "BI", "#FFFBEB", AMBER, ["Power BI", "semantic", "model", "(Import)"])]
    for x, w, t, f, c, l in cols:
        s.box(x, 40, w, 210, t, l, stroke=c, fill=f, head=c)
    for x1, x2, lab in ((170, 200, "ingest"), (410, 440, "dbt"), (670, 700, "dbt"), (870, 900, "")):
        s.arrow(x1, 145, x2, 145, color=DATA)
        if lab:
            s.text((x1 + x2) / 2, 135, lab, size=10, color=DATA, italic=True)
    s.text(500, 280, "Bronze lives in the lake as files; Silver and Gold are tables in the Dedicated SQL Pool (no Delta / Spark in the stack).",
           size=11, color=MID, italic=True)
    return s.render(1000)


def table_box(s, x, y, w, name, cols, color, kind):
    h = 34 + 17 * len(cols)
    s.rect(x, y, w, h, fill="#fff", stroke=color, sw=2)
    s.add(f'<path d="M{x} {y + 10} a10 10 0 0 1 10 -10 h{w - 20} a10 10 0 0 1 10 10 v16 h-{w} z" fill="{color}"/>')
    s.text(x + w / 2, y + 18, name, size=12, color="#fff", weight=700)
    s.text(x + w - 6, y + 40, kind, size=9, color=MID, anchor="end", italic=True)
    for i, c in enumerate(cols):
        s.text(x + 10, y + 44 + 17 * i, c, size=11, color=TEXT, anchor="start")
    return h


def fig6_star():
    s = Svg(1000, 600)
    s.text(500, 24, "Silver star schema — 3 facts, conformed dimensions, surrogate keys only", size=15, color=NAVY, weight=700)
    table_box(s, 380, 50, 240, "fct_loans", ["PK loan_id", "FK customer_sk", "FK disbursement_date_sk", "customer_id (degenerate)",
              "loan_amount_egp, tenor_months", "outstanding_balance, dpd", "loan_status, dpd_bucket", "is_default, is_open, is_pit_exact"], BLUE, "fact")
    table_box(s, 60, 330, 250, "fct_installments", ["PK installment_id", "FK loan_id → fct_loans", "FK customer_sk", "FK due_date_sk, paid_date_sk",
              "amount_due, amount_paid", "days_past_due, status"], BLUE, "fact")
    table_box(s, 690, 330, 250, "fct_collections", ["PK collection_id", "FK loan_id → fct_loans", "FK customer_sk", "FK collection_date_sk",
              "bucket, dpd_at_action", "amount_due, recovered_amount"], BLUE, "fact")
    table_box(s, 375, 300, 250, "dim_customer_history", ["PK customer_sk (= dbt_scd_id)", "customer_id (natural key)", "full_name (masked)",
              "risk_band, credit_score, segment", "valid_from, valid_to, is_current", "Tracks: full_name, risk_band,", "credit_score, segment"], SILVER, "SCD2")
    table_box(s, 60, 60, 230, "dim_date", ["PK date_sk (yyyymmdd)", "full_date, year, quarter", "month, week, is_month_end"], SILVER, "static (seed)")
    table_box(s, 710, 60, 250, "dim_limit_history", ["PK limit_sk", "customer_id, limit_type", "credit_limit_egp", "valid_from, valid_to, is_current"],
              SILVER, "SCD2 (events)")
    s.arrow(500, 300, 500, 210, "customer_sk", color=DATA, lx=545, ly=270)
    s.arrow(375, 400, 310, 400, "customer_sk", color=DATA, lx=343, ly=390)
    s.arrow(625, 400, 690, 400, "customer_sk", color=DATA, lx=657, ly=390)
    s.arrow(290, 110, 380, 110, "date_sk", color=DATA, lx=335, ly=100)
    s.arrow(185, 330, 185, 135, "date_sk", color=DATA, lx=215, ly=250)
    s.path("M815 330 L815 300 L650 300 L650 210 L620 210", color=DATA, label="loan_id", lx=760, ly=292)
    s.path("M185 455 L185 480 L350 480 L350 190 L380 190", color=DATA, label="loan_id", lx=260, ly=474)
    s.arrow(835, 150, 625, 330, "PIT range join on customer_id", color=CTRL, dash=True, lx=800, ly=255)
    s.text(500, 560, "Facts carry the customer_sk of the version valid on the fact date (point-in-time lookup at load).", size=11, color=MID, italic=True)
    s.text(500, 578, "dim_limit_history is never joined to facts on the natural key: marts take its current row, PIT queries use valid_from ≤ date < valid_to.",
           size=11, color=MID, italic=True)
    return s.render(1000)


def fig7_scd2():
    s = Svg(1000, 400)
    s.text(500, 24, "SCD Type 2 with dbt snapshots (the only SCD2 mechanism)", size=15, color=NAVY, weight=700)
    steps = [("1. Stage", ["dbt build staging:", "stg_customers (today)"]), ("2. Compare", ["dbt snapshot, strategy=check", "on the 4 tracked columns"]),
             ("3. Close", ["changed row: dbt_valid_to", "= this run's timestamp"]), ("4. Insert", ["new version: dbt_valid_from", "= same timestamp, valid_to NULL"]),
             ("5. Expose", ["valid_from = extract_date,", "valid_to = next version (LEAD)"])]
    for i, (t, l) in enumerate(steps):
        x = 20 + i * 196
        s.box(x, 50, 180, 90, t, l, stroke=NAVY, fill="#EFF6FF")
        if i < 4:
            s.arrow(x + 180, 95, x + 196, 95, color=DATA)
    s.text(500, 180, "Example — customer C001 moves from LOW to MEDIUM risk on 2024-06-15 (half-open interval [valid_from, valid_to))",
           size=12, color=NAVY, weight=600)
    head = ["customer_sk", "customer_id", "risk_band", "credit_score", "valid_from", "valid_to", "is_current"]
    rows = [["a91f…", "C001", "LOW", "712", "2023-01-10", "2024-06-15", "false"],
            ["c07b…", "C001", "MEDIUM", "641", "2024-06-15", "9999-12-31 *", "true"]]
    xs = [40, 175, 300, 415, 540, 680, 840]
    s.rect(20, 195, 960, 30, fill=NAVY, stroke=NAVY, rx=6)
    for x, h in zip(xs, head):
        s.text(x, 215, h, size=12, color="#fff", weight=700, anchor="start")
    for r, row in enumerate(rows):
        y = 225 + r * 32
        s.rect(20, y, 960, 32, fill="#F1F5F9" if r % 2 else "#fff", stroke=GRAY, rx=0)
        for x, v in zip(xs, row):
            s.text(x, y + 21, v, size=12, color=RED if v == "2024-06-15" else TEXT, anchor="start")
    s.text(40, 320, "* the snapshot keeps dbt_valid_to = NULL for the current row; dim_customer_history shows COALESCE(dbt_valid_to, '9999-12-31')",
           size=11, color=MID, anchor="start", italic=True)
    s.text(40, 340, "  and is_current = (dbt_valid_to IS NULL). valid_to of the old row = valid_from of the new row, so a date belongs to exactly one version.",
           size=11, color=MID, anchor="start", italic=True)
    s.text(40, 365, "History before go-live: every customer from the join date (quarterly 2021-2025, monthly 2026) from customer_snapshots.",
           size=11, color=MID, anchor="start", italic=True)
    return s.render(1000)


def fig8_lineage():
    s = Svg(1050, 520)
    s.text(525, 24, "dbt lineage — bronze sources → staging → snapshot → Silver → Gold", size=15, color=NAVY, weight=700)
    src = ["customers", "customer_snapshots", "limits", "loans", "installments", "collections", "accounts / cards / transactions"]
    stg = ["stg_customers", "stg_customer_snapshots", "stg_limits", "stg_loans", "stg_installments", "stg_collections", "stg_accounts …"]
    def col(x, items, color, w=180, top=60):
        ys = []
        for i, t in enumerate(items):
            y = top + i * 58
            s.rect(x, y, w, 40, fill="#fff", stroke=color, sw=2, rx=8)
            s.text(x + w / 2, y + 25, t, size=11, color=NAVY, weight=600)
            ys.append(y + 20)
        return ys
    s.text(110, 50, "bronze (source)", size=11, color=BRONZE, weight=700)
    s.text(320, 50, "staging", size=11, color=SILVER, weight=700)
    s.text(530, 50, "snapshot / silver", size=11, color=SILVER, weight=700)
    s.text(850, 50, "gold marts", size=11, color=GOLD, weight=700)
    a = col(20, src, BRONZE)
    b = col(230, stg, SILVER)
    for y1, y2 in zip(a, b):
        s.arrow(200, y1, 230, y2, color=DATA)
    silver = [("customer_history_snapshot", 60), ("dim_customer_history", 130), ("dim_limit_history", 200), ("fct_loans", 270),
              ("fct_installments", 340), ("fct_collections", 410)]
    for t, y in silver:
        s.rect(450, y, 200, 40, fill="#F3F4F6", stroke=SILVER, sw=2, rx=8)
        s.text(550, y + 25, t, size=11, color=NAVY, weight=600)
    s.rect(450, 470, 200, 36, fill="#fff", stroke=MID, sw=1.5, rx=8, dash=True)
    s.text(550, 493, "seed: dim_date", size=11, color=MID)
    s.arrow(410, b[0], 450, 80, color=DATA)                     # stg_customers -> snapshot
    s.arrow(410, b[1], 450, 150, color=DATA)                    # snapshots back-fill -> dim
    s.arrow(550, 100, 550, 130, color=DATA)                     # snapshot -> dim
    s.arrow(410, b[2], 450, 220, color=DATA)
    s.arrow(410, b[3], 450, 290, color=DATA)
    s.arrow(410, b[4], 450, 360, color=DATA)
    s.arrow(410, b[5], 450, 430, color=DATA)
    gold = [("mart_customer360", 110), ("mart_loan_performance", 220), ("mart_collections", 330), ("mart_risk_migration", 420)]
    for t, y in gold:
        s.rect(760, y, 200, 44, fill="#FFFBEB", stroke=GOLD, sw=2, rx=8)
        s.text(860, y + 27, t, size=12, color=NAVY, weight=700)
    for y1, y2 in ((150, 125), (220, 135), (290, 140), (290, 240), (360, 245), (430, 350), (150, 440)):
        s.arrow(650, y1, 760, y2, color=DATA)
    s.text(860, 490, "+ int_customer_risk_changes (ephemeral) feeds mart_risk_migration", size=10, color=MID, italic=True)
    return s.render(1050)


def fig9_azure():
    s = Svg(1000, 470)
    s.rect(10, 10, 980, 450, fill="#F0F7FF", stroke=BLUE, dash=True)
    s.text(500, 34, "Resource group rg-fintech-customer360-dev (West Europe) — Dev/Test sizing", size=14, color=BLUE, weight=700)
    svc = [(30, 60, "ADLS Gen2", ["container bronze (raw Parquet)", "HNS on, Standard LRS", "RBAC: pipeline MI + DE only"], BRONZE),
           (270, 60, "Synapse Dedicated SQL Pool", ["DW100c, paused when idle", "schemas bronze (external),", "silver, gold"], NAVY),
           (510, 60, "AKS + Airflow", ["3 × B2s nodes (spot workers)", "Helm apache-airflow 2.x", "KubernetesExecutor"], PURPLE),
           (750, 60, "Power BI Service", ["Pro licences (5 users)", "Import mode, RLS", "refresh triggered by DAG"], AMBER),
           (30, 220, "Key Vault", ["Synapse login, storage key,", "PII hash salt, dbt profile"], SILVER),
           (270, 220, "Azure Monitor", ["Log Analytics workspace", "alerts → email + Teams"], SILVER),
           (510, 220, "Container Registry", ["Basic: dbt + Airflow images", "version-tagged"], SILVER),
           (750, 220, "GitHub Actions", ["CI: dbt compile/test (PR)", "CD: images → ACR → AKS"], SILVER)]
    for x, y, t, l, c in svc:
        s.box(x, y, 220, 120 if y == 60 else 100, t, l, stroke=c, head=c)
    s.rect(30, 340, 940, 105, fill="#fff", stroke=GRAY)
    s.text(500, 362, "Estimated monthly cost (list prices, Dev/Test, before tax — verify in the Azure pricing calculator)", size=12, color=NAVY, weight=700)
    items = ["ADLS Gen2 ~$5", "Synapse DW100c ~1.5 h/day ~$55", "AKS 3×B2s ~$110", "ACR Basic ~$5", "Key Vault ~$1", "Monitor ~$10",
             "Power BI Pro 5 × $14 = $70"]
    for i, t in enumerate(items):
        s.text(60 + (i % 4) * 230, 390 + (i // 4) * 22, t, size=11, color=TEXT, anchor="start")
    s.text(500, 438, "Total ≈ $256 / month  (no Data Factory: ingestion runs as an Airflow task)", size=12, color=BLUE, weight=700)
    return s.render(1000)


def fig10_states():
    s = Svg(900, 400)
    s.text(450, 24, "Risk migration — every change between bands is a transition (BR-06)", size=15, color=NAVY, weight=700)
    st = {"LOW": (150, 230, GREEN), "MEDIUM": (450, 110, AMBER), "HIGH": (750, 230, RED)}
    for k, (x, y, c) in st.items():
        s.add(f'<circle cx="{x}" cy="{y}" r="58" fill="#fff" stroke="{c}" stroke-width="3"/>')
        s.text(x, y - 4, k, size=15, color=c, weight=800)
        s.text(x, y + 16, {"LOW": "score ≥ 680", "MEDIUM": "580 – 679", "HIGH": "< 580"}[k], size=11, color=MID)
    s.arrow(205, 205, 395, 125, "worsened", color=RED, lx=270, ly=150)
    s.arrow(400, 145, 210, 225, "improved", color=GREEN, lx=320, ly=205)
    s.arrow(505, 125, 695, 205, "worsened", color=RED, lx=630, ly=150)
    s.arrow(690, 225, 500, 145, "improved", color=GREEN, lx=580, ly=205)
    s.arrow(210, 255, 690, 255, "worsened (skip)", color=RED, lx=450, ly=250)
    s.arrow(690, 280, 210, 280, "improved (skip)", color=GREEN, lx=450, ly=298)
    s.text(450, 345, "direction = 'worsened' | 'improved'; steps = |rank(to) − rank(from)| (1 or 2). risk_band comes from the source system;",
           size=11, color=MID, italic=True)
    s.text(450, 363, "the score rule above is the source's own rule and is only checked by a dbt warning test (0 mismatches in the data).",
           size=11, color=MID, italic=True)
    return s.render(900)


PHASES = [("Analysis & requirements", 1, 1), ("Data generation", 2, 2), ("Azure setup", 3, 3), ("Bronze ingestion", 3, 4),
          ("Staging + quarantine", 4, 5), ("SCD2 snapshots", 5, 6), ("Silver dims & facts", 6, 7), ("Gold marts", 8, 9),
          ("Airflow end-to-end", 10, 10), ("Power BI model + dashboards", 10, 11), ("Testing & data quality", 4, 12),
          ("Documentation & demo", 12, 12)]
DEPS = [(0, 1), (1, 3), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 8), (7, 9), (8, 11), (9, 11)]


def fig11_gantt():
    s = Svg(1000, 520)
    x0, wk, top, rh = 250, 60, 60, 34
    s.text(500, 24, "12 phases over 12 weeks — arrows = finish-to-start dependencies", size=15, color=NAVY, weight=700)
    for w in range(12):
        s.rect(x0 + w * wk, 36, wk, 22, fill=NAVY if w % 2 == 0 else "#1B2E45", stroke=NAVY, rx=0)
        s.text(x0 + w * wk + wk / 2, 52, f"W{w + 1}", size=11, color="#fff", weight=700)
        s.add(f'<line x1="{x0 + w * wk}" y1="58" x2="{x0 + w * wk}" y2="{top + 12 * rh}" stroke="{GRAY}"/>')
    s.add(f'<line x1="{x0 + 12 * wk}" y1="58" x2="{x0 + 12 * wk}" y2="{top + 12 * rh}" stroke="{GRAY}"/>')
    bars = {}
    for i, (name, a, b) in enumerate(PHASES):
        y = top + i * rh
        s.text(20, y + 22, f"{i + 1:>2}. {name}", size=12, color=TEXT, anchor="start")
        c = AMBER if i == 2 else GREEN          # v1.7: every phase done; Azure setup ready and tested offline
        x = x0 + (a - 1) * wk + 3
        w = (b - a + 1) * wk - 6
        s.rect(x, y + 6, w, rh - 12, fill=c, stroke=c, rx=5, opacity=0.9)
        bars[i] = (x, y + rh / 2, x + w)
    for p, q in DEPS:
        x1, y1, e1 = bars[p]
        x2, y2, _ = bars[q]
        s.path(f"M{e1} {y1} L{e1 + 6} {y1} L{e1 + 6} {y2} L{x2} {y2}" if x2 > e1 + 6 else f"M{e1} {y1} L{e1 + 4} {y1} L{e1 + 4} {y2 - 10} L{x2 + 8} {y2 - 10} L{x2 + 8} {y2 - 8}",
               color=MID)
    ly = top + 12 * rh + 26
    for i, (c, t) in enumerate([(GREEN, "done (1, 2, 4-8)"), (BLUE, "planned"), (AMBER, "in progress / continuous (3, 9, 10 local only, 11)")]):
        s.rect(260 + i * 210, ly - 11, 14, 14, fill=c, stroke=c, rx=3)
        s.text(280 + i * 210, ly, t, size=11, color=MID, anchor="start")
    return s.render(1000)


RISKS = [("R-01", "High", "High"), ("R-02", "Medium", "High"), ("R-03", "Medium", "Medium"), ("R-04", "Low", "Critical"),
         ("R-05", "Medium", "Medium"), ("R-06", "Low", "Medium"), ("R-07", "Medium", "Low")]


def fig12_matrix():
    s = Svg(820, 470)
    probs, impacts = ["Low", "Medium", "High"], ["Low", "Medium", "High", "Critical"]
    x0, y0, cw, ch = 140, 50, 160, 85
    s.text(410, 28, "Risk matrix — probability × impact (score = p × i)", size=15, color=NAVY, weight=700)
    for pi, p in enumerate(probs):
        for ii, im in enumerate(impacts):
            score = (pi + 1) * (ii + 1)
            fill = "#DCFCE7" if score <= 2 else ("#FEF3C7" if score <= 4 else ("#FED7AA" if score <= 6 else "#FECACA"))
            x, y = x0 + ii * cw, y0 + (2 - pi) * ch
            s.rect(x, y, cw, ch, fill=fill, stroke="#fff", rx=0, sw=3)
    for ii, im in enumerate(impacts):
        s.text(x0 + ii * cw + cw / 2, y0 + 3 * ch + 22, im, size=12, color=TEXT, weight=600)
    for pi, p in enumerate(probs):
        s.text(x0 - 12, y0 + (2 - pi) * ch + ch / 2 + 4, p, size=12, color=TEXT, weight=600, anchor="end")
    s.text(x0 + 2 * cw, y0 + 3 * ch + 46, "Impact →", size=12, color=NAVY, weight=700)
    s.add(f'<text x="40" y="{y0 + 1.5 * ch}" font-size="12" fill="{NAVY}" font-weight="700" text-anchor="middle" '
          f'transform="rotate(-90 40 {y0 + 1.5 * ch})" font-family="Segoe UI">Probability →</text>')
    cells = {}
    for r, p, im in RISKS:
        cells.setdefault((p, im), []).append(r)
    for (p, im), rs in cells.items():
        ii, pi = impacts.index(im), probs.index(p)
        cx, cy = x0 + ii * cw + cw / 2, y0 + (2 - pi) * ch + ch / 2
        for k, r in enumerate(rs):
            dx = (k - (len(rs) - 1) / 2) * 62
            s.add(f'<circle cx="{cx + dx}" cy="{cy}" r="24" fill="{NAVY}"/>')
            s.text(cx + dx, cy + 4, r, size=11, color="#fff", weight=700)
    ly = y0 + 3 * ch + 80
    for i, (c, t) in enumerate([("#DCFCE7", "low (1-2)"), ("#FEF3C7", "moderate (3-4)"), ("#FED7AA", "significant (6)"), ("#FECACA", "high (8-12)")]):
        s.rect(140 + i * 160, ly - 12, 16, 16, fill=c, stroke=GRAY, rx=3)
        s.text(162 + i * 160, ly + 1, t, size=11, color=MID, anchor="start")
    return s.render(820)


ALL = [fig1_context, fig2_container, fig3_dbt, fig4_dag, fig5_medallion, fig6_star, fig7_scd2, fig8_lineage, fig9_azure,
       fig10_states, fig11_gantt, fig12_matrix]
