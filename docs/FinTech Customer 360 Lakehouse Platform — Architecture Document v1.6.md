DEPI Graduation Project · Data Engineering Track

# FinTech Customer 360° Lakehouse Platform

Architecture Design Document — C4 Model & Technical Specification

Document Version

v1.6 — Power BI dashboards complete per §14 (3 Dec 2026)

Date

November 2026

Classification

Academic — DEPI internal use

Program

DEPI — Data Engineering Track

Methodology

C4 Model (Simon Brown)

Status

Submitted for review

Technology Stack

🐍 Python 3.11🔵 Azure Data Lake Gen2 ⚡ Azure Synapse Dedicated SQL Pool🔄 Apache Airflow 2.x 📐 dbt Core 1.8 + dbt-synapse🗄️ T-SQL 📊 Power BI (Import)🐙 GitHub

Index

## Table of Contents

01

Executive Summary

02

Business Requirements & KPIs

03

C4 Level 1 — System Context

04

C4 Level 2 — Container Diagram

05

C4 Level 3 & 4 — Components and Code

06

Medallion Lakehouse Architecture

07

Data Model — Dimensional Design

08

SCD Type 2 — Historical Tracking

09

dbt Model Lineage & Structure

10

Airflow DAG — Orchestration Design

11

Azure Infrastructure, Security & PII

12

Data Quality Framework

13

Data Marts & Semantic Model

14

Reporting Layer — Power BI

15

Source-to-Target Mapping

16

Project Roadmap

17

Risks & Mitigation

18

Technology Stack Summary

19

Glossary

✅

**What changed in v1.6 (3 Dec 2026):** the four dashboards now cover everything §14 lists. Customer 360 is point in time: an As-of date slicer shows the risk band, score, segment and credit limit valid on that date (the SCD2 version), plus score and limit history lines. Risk Analytics adds the credit score distribution and the risk band trend from the new Gold mart `mart_risk_band_trend` (customers by band as of every month end, reconciled to today’s 100,000 customers). Collections adds arrears today by DPD bucket and by product. Slicers are drop-downs that fit their box. Checked in Power BI Desktop against DuckDB (one customer on two dates, trend totals, every page).

📈

**What changed in v1.5 (3 Dec 2026):** the overdue trend of BR-04/05 is built: Gold mart `mart_portfolio_snapshot` holds the arrears of the open book as of every month end and the extract date (segment × product × DPD bucket), rebuilt from the installment schedule; written-off loans leave the book on their write-off date (oldest unpaid due date + 180 days, the source rule). On the extract date it equals the book’s overdue (246.4 M EGP); a dbt test reconciles it. In Power BI the Arrears measure takes the last snapshot of a period, never a sum of month ends.

📊

**What changed in v1.4 (3 Dec 2026):** the Power BI semantic model and the four dashboards (§13, §14) are built as a Power BI project (PBIP, generated as text and tested): 10 tables, 13 single-direction relationships, 22 DAX measures, row-level security by segment. Opened and refreshed in Power BI Desktop, every measure equals the Gold number computed in DuckDB, RLS limits each role to its segment, and the four pages are shown in §14 as they render.

🚀

**What changed in v1.3 (3 Dec 2026):** the four Gold marts (§13) are built and reconciled to Silver (100,000 customers, NPL ratio 1.51%, recovery rate 11.17%, 150,148 risk migrations); credit limits are linked to loans (the line covers the open loans, 202,566 limit events, utilization never above 100%, so limit_utilization_pct is DECIMAL(9,2)); the whole DAG (§10) runs end to end on this PC in Docker (FINTECH_ENV=local, DuckDB) — 11/11 tasks; source freshness is skipped when a past day is replayed.

🔎

**What changed in v1.2 (audit, 29 Nov 2026):** the daily DAG works on a landing folder per day with a _SUCCESS marker and runs the days in order; snapshot versions start at the extract date and valid_to is derived over the whole history (no overlap possible); every customer has a history from the join date, so every fact is joined to the exact customer version (100%); credit-limit events are one per day; quarantine cascades from customers to loans, installments and collections; outstanding_balance is remaining principal; closed loans carry no arrears; the PII salt is a required secret; a Bronze file is only published after its row count matches; a departmental dashboard prototype (Arabic / English, roles, row-level security, password recovery) runs on Silver. Numbers in this document are the real results of the current data.

🚧

**Build status:** Bronze, staging, SCD2, Silver and the **Gold marts (§13)** are built and tested locally (DuckDB stand-in for Synapse), and the **Airflow DAG (§10) runs end to end locally in Docker**. The **Power BI model and dashboards (§13, §14)** are built and verified in Power BI Desktop on Parquet exported from Gold. Nothing has run on Azure yet: the Synapse DDL, dbt-synapse, the Azure mode of the DAG and the publish / refresh in the Power BI service are written and tested offline only.

📝

**What changed in v1.1:** Silver and Gold moved to a Synapse **Dedicated** SQL Pool (the serverless pool cannot hold tables or run MERGE); SCD2 is implemented **only** with dbt snapshots (the hand-written MERGE was removed); the DAG now runs staging before the snapshot; Power BI uses Import mode refreshed by the DAG; ingestion is an Airflow task (no Data Factory); one list of tracked columns, one freshness rule and one naming scheme throughout; PII handling, a semantic model, the default definition and all three fact tables were added; every diagram was redrawn.

Section 01

## Executive Summary

A unified Azure data platform that gives a 360° view of every FinTech customer — history, risk profile, loan, installment and collections performance — refreshed every night (daily batch, T+1, Gold ready by 06:00).

9

Source tables · 4 domains

3

Lakehouse Layers

<24h

Data Freshness SLA

>95%

Pipeline Success Rate

#### 🎯 Project Mission

Build a data platform on **Microsoft Azure** that consolidates customer, account, card, loan, installment, collection and credit-limit data from the operational system, applies the medallion pattern (Bronze → Silver → Gold) and delivers a Customer 360 view to business users in Power BI.

It provides **point-in-time analytics**, **history through SCD Type 2** and **risk-migration monitoring**.

#### 🏗️ Architectural Approach

**Bronze** is raw Parquet in ADLS Gen2; **Silver** and **Gold** are tables in an Azure Synapse **Dedicated SQL Pool**, built by **dbt** (staging, snapshots, Silver dimensions/facts, Gold marts and tests). **Apache Airflow** on AKS orchestrates every step, including ingestion and the Power BI refresh.

The pattern is the medallion design popularised by lakehouse platforms; this stack uses plain Parquet files (no Delta Lake / Spark).

📌

**Architecture style:** the C4 Model — Level 1 System Context (§3), Level 2 Containers (§4), Level 3 Components and Level 4 Code (§5, with the code listings in §8 and §12).

Section 02

## Business Requirements & KPIs

What the business needs and how success is measured.

| # | Business Requirement | Priority | Addressed By | KPI |
|---|---|---|---|---|
| **BR-01** | Track customer attribute history: **full name, risk band, credit score, segment** (credit-limit history: BR-07) | Critical | customer_history_snapshot (dbt snapshot) → dim_customer_history | 100% of changes captured |
| **BR-02** | Point-in-time reporting — customer state at any past date | Critical | valid_from / valid_to on SCD2 dimensions | PIT query < 5 s |
| **BR-03** | Customer 360 — one row per customer with all KPIs | Critical | mart_customer360 (Gold) | 100% of customers present |
| **BR-04** | Loan portfolio performance (DPD, overdue trend, tenor, default rate) | High | fct_loans, fct_installments → mart_loan_performance, mart_portfolio_snapshot | Daily refresh, reconciles to source |
| **BR-05** | Collections analytics — DPD buckets, **recovery rate**, overdue trend | High | fct_collections → mart_collections; fct_installments → mart_portfolio_snapshot | Recovery rate tracked weekly |
| **BR-06** | Risk migration — every band change, incl. direct jumps (High→Low, Low→High) | High | int_customer_risk_changes → mart_risk_migration; dim_customer_history → mart_risk_band_trend | Transitions counted monthly; band mix at every month end |
| **BR-07** | Credit-limit history — every limit change with effective dates | Medium | dim_limit_history (SCD2 from limit events) | Zero missed limit events |
| **BR-08** | Pipeline reliability and freshness monitoring | Medium | dbt tests + source freshness + Airflow alerts | Success >95%, freshness <24h |

📏

**Freshness SLA (one rule used everywhere):** Gold reflects the previous day's extract by 06:00. dbt source freshness warns when Bronze is older than **24 h** and errors after **26 h** (one missed daily load plus the 2-hour file-sensor window).

Section 03

## C4 Level 1 — System Context Diagram

Who uses the platform and which external systems it depends on.

Figure 1 — C4 Level 1: the platform, its four user groups and three external systems

#### 👥 Users

- **Business Analyst** — executive dashboards

- **Risk Manager** — risk migration and score trends

- **Collections Team** — DPD buckets and recovery rate

- **Data Engineer** — builds and operates the pipeline

#### 🔌 External systems

- **Operational source system** — the source of truth. In this project it is simulated: a local Faker generator builds an SQLite operational database (`fintech_source.db`) that exports one CSV set per day.

- **Power BI Service** — semantic model and dashboards (Import).

- **GitHub** — code and CI/CD.

Section 04

## C4 Level 2 — Container Diagram

The deployable units, where each layer lives, and who triggers whom.

Figure 2 — C4 Level 2: data flows (solid) and control flows (dashed) between containers

| Container | Technology | Responsibility |
|---|---|---|
| Data Generator + Operational DB | Python/Faker, SQLite (local, outside Azure) | Simulated source of truth; exports the daily CSV extract |
| Apache Airflow | Airflow 2.x on AKS | The only orchestrator: sensors, ingestion task, dbt runs, pool resume/pause, Power BI refresh |
| Ingestion task | Python (runs inside an Airflow worker) | Reads the extract, checks the contract, writes Bronze Parquet to ADLS |
| ADLS Gen2 | Storage account, container `bronze` | Bronze files only (raw, immutable) |
| Synapse Dedicated SQL Pool | DW100c, T-SQL | Schema `bronze` = external tables over ADLS; `silver` and `gold` = tables |
| dbt Core | dbt 1.8 + dbt-synapse (AKS pod); local development: dbt 1.12 + dbt-duckdb | Builds and tests every Silver/Gold model in the pool |
| Power BI Service | Semantic model, Import mode | Dashboards; refreshed by the DAG after Gold succeeds |

Section 05

## C4 Level 3 & 4 — Components and Code

Inside the dbt container, and the code level.

### 5.1 — dbt container: components

Figure 3 — C4 Level 3: dbt components and the order the DAG runs them

### 5.2 — Code level (C4 Level 4)

For a SQL transformation project the code level is the dbt code itself. The two key listings are the snapshot configuration and the dimension built on it (§8), and the test definitions (§12). File layout:

dbt project layout

models/sources.yml # 9 bronze sources + freshness models/staging/stg_*.sql # clean, cast, hash PII, valid rows only models/staging/stg_*__rejected.sql # quarantine: failing rows + reason snapshots/customer_history_snapshot.sql models/silver/dim_customer_history.sql, dim_limit_history.sql, fct_loans.sql, fct_installments.sql, fct_collections.sql, int_customer_risk_changes.sql models/marts/mart_customer360.sql, … (phase 7) seeds/dim_date.csv, seeds/risk_band_rules.csv macros/hash_pii.sql, date_sk.sql, safe_divide.sql, latest_extract.sql tests/assert_one_current_row_per_customer.sql

Section 06

## Medallion Lakehouse Architecture

Where each layer lives and what it guarantees.

Figure 5 — Medallion layers: Bronze files in ADLS, Silver and Gold tables in the Dedicated SQL Pool, Power BI on Gold

#### 🥉 Bronze — ADLS Gen2

- Parquet files (snappy, readable by PolyBase), one folder per table

- Partitioned by `extract_date` (the daily extract; named so because customer_snapshots has its own `snapshot_date` column)

- Audit columns: `ingestion_time`, `source_file`, `batch_id`, `extract_date`

- Zero transformation: only typed by the data contract; a contract break stops the load

- Immutable: a loaded partition is never rewritten (replayable)

#### 🥈 Silver — Dedicated SQL Pool

- Staging views (clean, cast, PII hashed) + quarantine models

- SCD2: dim_customer_history (snapshot), dim_limit_history (limit events)

- dim_date (seed)

- Facts: fct_loans, fct_installments, fct_collections

- Tested by dbt before Gold is built

#### 🥇 Gold — Dedicated SQL Pool phase 7

- mart_customer360 (primary deliverable)

- mart_loan_performance

- mart_collections

- mart_risk_migration

- Read by the Power BI semantic model (Import)

Section 07

## Data Model — Dimensional Design (Star Schema)

Silver is a star schema with SCD2 dimensions; facts join dimensions only on surrogate keys.

Figure 6 — Star schema: three facts, conformed dimensions, PIT range join for limits

### 7.1 — Key table specifications

| Table | Type | Layer | Key Columns | Rows (current data) | Load Method |
|---|---|---|---|---|---|
| **dim_customer_history** | SCD2 dimension | Silver | customer_sk (= dbt_scd_id), customer_id, valid_from, valid_to, is_current | 1,897,121 versions (100,000 current) | dbt snapshot (check) + back-fill from customer_snapshots (every customer, from the join date) |
| **dim_limit_history** | SCD2 dimension | Silver | limit_sk, customer_id, limit_type, credit_limit_egp, valid_from, valid_to | 202,566 (one per limit event) | Built from limit events, one per customer + type + day: valid_to = next effective_date (LEAD) |
| **dim_date** | Static dimension | Silver | date_sk, full_date, year, quarter, month, week | 9,496 (2021-2046, longest loans mature 2046) | dbt seed |
| **fct_loans** | Fact (accumulating) | Silver | loan_id, customer_sk, disbursement_date_sk, balance, dpd, status, is_open, is_pit_exact | 122,620 | Incremental, unique_key = loan_id, delete+insert (updates replace the row) |
| **fct_installments** | Fact (transaction) | Silver | installment_id, loan_id, customer_sk, due/paid date_sk, is_pit_exact | 2,239,164 | Incremental, unique_key = installment_id |
| **fct_collections** | Fact (transaction) | Silver | collection_id, loan_id, customer_sk, collection_date_sk, bucket, is_pit_exact | 40,637 | Incremental, unique_key = collection_id |
| **mart_customer360** | Gold mart (phase 7) | Gold | customer_id, current risk, limit, exposure, overdue | 100,000 | Full refresh daily |
| **mart_risk_migration** | Gold mart (phase 7) | Gold | customer_id, from_risk, to_risk, migration_date, direction, steps | 150,148 | Full refresh daily |

🔑

**Join rules:** facts store the `customer_sk` of the customer version valid on the fact date (looked up once at load with `valid_from ≤ date < valid_to`), so joins never fan out. `dim_limit_history` is not joined to facts on `customer_id`: marts use its current rows (summed per customer across limit types) and PIT questions use the same date-range condition. `is_pit_exact` = 1 when the version really covers the fact date — 100% for all three facts on the current data. `is_open` = 1 for Active - Current, Active - Overdue and Default (NPL): the open book used for exposure and overdue.

Section 08

## SCD Type 2 — Historical Tracking Design

One mechanism: dbt snapshots. No hand-written MERGE.

Figure 7 — SCD2 steps and the resulting rows for one customer

#### 📐 Snapshot configuration

snapshots/customer_history_snapshot.sql

{% snapshot customer_history_snapshot %} {{ config( target_schema = 'silver', unique_key = 'customer_id', strategy = 'check', check_cols = ['full_name', 'risk_band', 'credit_score', 'segment'], invalidate_hard_deletes = false ) }} -- extract_date (not tracked) = the business date of the version select customer_id, full_name, risk_band, credit_score, segment, city, extract_date from {{ ref('stg_customers') }} {% endsnapshot %} -- dbt adds: dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to -- current row: dbt_valid_to IS NULL (dbt 1.8)

#### 🧱 Dimension on top of the snapshot

models/silver/dim_customer_history.sql

with versions as ( select dbt_scd_id as customer_sk, customer_id, full_name, risk_band, credit_score, segment, city, cast(extract_date as datetime2) as valid_from, dbt_valid_to as deleted_at -- last version of the day only from {{ ref('customer_history_snapshot') }} union all -- history before go-live select ... from {{ ref('int_customer_backfill') }} ) select v.*, coalesce(lead(valid_from) over (partition by customer_id order by valid_from), deleted_at, '9999-12-31') as valid_to, case when lead(...) is null and deleted_at is null then 1 else 0 end as is_current from versions v

#### Rules

- **Tracked columns** (the same list in BR-01, the snapshot and the star schema): `full_name, risk_band, credit_score, segment`. `credit_limit` is not a customers column — it lives in `limits.csv` and is historised by `dim_limit_history`.

- **Intervals are half-open** `[valid_from, valid_to)`: the closed row's valid_to equals the new row's valid_from, so every date maps to exactly one version.

- **NULL-safe change detection** is done by the check strategy itself (no `<>` comparisons in our code).

- **Surrogate key** = `dbt_scd_id` (generated by dbt for every version); back-filled versions get a hash of (customer_id, valid_from).

- **valid_from** of a snapshot version is the `extract_date` it was captured from (the business date), not the dbt run time; several runs on one extract keep only the last version of that day. **valid_to** is the next version's valid_from computed over the whole history (back-fill + snapshot), so versions cannot overlap by construction.

- **Back-fill**: every customer has a score history from the join date (quarterly 2021-2025, monthly 2026); only months before the first snapshot version are used. If the last back-filled state equals the first snapshot version they are merged (no false change at the seam). Result: 1,897,121 versions, 150,148 risk-band changes.

- **Limits**: limits.csv is already an event log with `effective_date`, so dim_limit_history is derived with `LEAD(effective_date) OVER (PARTITION BY customer_id, limit_type ORDER BY effective_date)` — a snapshot would only see today's state. Several events of one customer + type on the same day keep only the last one (no zero-length versions).

- **Quarantined or missing customer**: `invalidate_hard_deletes = false` — a customer absent from an extract keeps its last valid version current (its new loans and installments are quarantined with it); the dimension's relationship test to staging only warns, so one bad row never stops the pipeline. Back-filled versions take name / city from the first snapshot version, so a later quarantine never removes history that facts point to (verified with a simulated day).

- **Tests**: exactly one current row per customer_id; contiguous customer and limit histories (singular tests) — guard risk R-04.

Section 09

## dbt Model Lineage & Structure

How every Bronze source reaches the Gold marts.

Figure 8 — dbt lineage: all three facts, both SCD2 dimensions and the date seed are produced by named models

| Folder | Materialization | Schema | Models |
|---|---|---|---|
| staging | view (stg_customers: table — the PII salt must not sit in a view definition) | silver | stg_customers, stg_customer_snapshots, stg_limits, stg_loans, stg_installments, stg_collections, stg_accounts, stg_cards, stg_transactions (+ 4 *__rejected tables) |
| snapshots | snapshot | silver | customer_history_snapshot |
| silver | table / incremental | silver | dim_customer_history, dim_limit_history, fct_loans, fct_installments, fct_collections; int_customer_backfill (ephemeral) |
| seeds | seed | silver | dim_date, risk_band_rules |
| marts (phase 7) | table | gold | mart_customer360, mart_loan_performance, mart_collections, mart_risk_migration, mart_portfolio_snapshot, mart_risk_band_trend; int_customer_risk_changes (ephemeral) |

Section 10

## Airflow DAG — Orchestration Design

One DAG, in dependency order; Airflow is the only orchestrator.

Figure 4 — DAG fintech_customer360: 11 tasks, staging before snapshot, pool paused at the end

| Task | Operator | Purpose |
|---|---|---|
| wait_for_extract | FileSensor on landing/{{ ds }}/_SUCCESS (timeout 2 h, then alert) | The source writes the day's 9 CSV files to landing/{{ ds }}/ and the _SUCCESS marker last |
| ingest_bronze | BashOperator (Python) | bronze/ingest_bronze.py --extract-date {{ ds }} --source-dir landing/{{ ds }} → ADLS; a file is published only after its row count matches |
| bronze_contract_checks | BashOperator (pytest) | Row counts, row-for-row equality with that day's files (BRONZE_TEST_EXTRACT_DATE), audit columns, keys, foreign keys |
| resume_sql_pool / pause_sql_pool | Azure Synapse operator | Pay for the pool only while the DAG runs (pause uses trigger_rule=all_done) |
| dbt_source_freshness | BashOperator | dbt source freshness (warn 24 h, error 26 h) — only for a run that is due now; a replay / backfill of a past day logs "skipped (replay)" (its data is old by definition) |
| dbt_build_staging → dbt_snapshot → dbt_build_silver → dbt_build_gold | BashOperator (dbt) | dbt seed first; every command gets --vars extract_date = {{ ds }} so staging reads exactly that day; run + test each layer; a failing test stops downstream |
| refresh_powerbi | airflow/scripts/refresh_powerbi.py (Power BI REST API) | Import-mode refresh after Gold succeeds; logs "not configured" and exits 0 until Power BI exists, so it never stalls the DAG |

📅

**Days run one at a time and in order** (catchup, max_active_runs = 1, depends_on_past): staging reads the newest extract and the snapshot records that day's changes, so a skipped or parallel day would lose or reorder history. dbt runs with `DBT_TARGET=synapse`; each layer builds with `--indirect-selection cautious`. Ingestion skips a partition that already exists locally or in ADLS, so a retried pod never duplicates Bronze; the pods share the project volume, so the Bronze checks see the lake.

🐳

**Local run (phase 8, verified 3 Dec 2026):** `airflow\RUN_AIRFLOW.bat test 2026-11-22` runs the same DAG in Docker (Airflow 2.10.5 + a pinned dbt venv, project mounted at `/opt/fintech`) with `FINTECH_ENV=local`: dbt target `local` (DuckDB); the ADLS upload and the pool resume / pause log "skipped (local)". Result: 11/11 tasks successful, Gold numbers unchanged. `RUN_AIRFLOW.bat` without arguments opens the Airflow UI on `localhost:8080`.

Section 11

## Azure Infrastructure, Security & PII

Services, sizing and how personal data is protected.

Figure 9 — Azure resource group (Dev/Test), services and estimated monthly cost

### 11.1 — Azure services

| Azure Service | Purpose | SKU / Tier | Config |
|---|---|---|---|
| **ADLS Gen2** | Bronze files (raw Parquet) | Standard LRS | HNS on; container `bronze`; RBAC: pipeline managed identity + data engineers |
| **Synapse Dedicated SQL Pool** | Silver + Gold tables, external tables over Bronze | DW100c | Schemas bronze / silver / gold; paused outside the run; result-set caching on |
| **AKS** | Airflow scheduler + workers, dbt pods | 3 × B2s (spot for workers) | Helm apache-airflow 2.x, KubernetesExecutor |
| **Container Registry** | dbt + Airflow images | Basic | Version-tagged, pulled by AKS |
| **Key Vault** | Secrets | Standard | Synapse login, storage key, PII hash salt, dbt profile |
| **Azure Monitor + Log Analytics** | Logs and alerts | Pay-per-GB | Pipeline failure → email + Teams |
| **Power BI Service** | Semantic model + dashboards | Pro (5 users) | Import, RLS, refresh via REST API |
| **GitHub Actions** | CI/CD | Free tier | PR: dbt compile + test; main: build images → ACR → AKS |

### 11.2 — Security and personal data (PII)

| Data | Where | Protection |
|---|---|---|
| national_id | Bronze only | Never leaves Bronze in clear: stg_customers (a table, not a view) keeps `national_id_hash` = SHA2_256(salt + id); the salt is read from the one-row table `security.pii_salt` (written from Key Vault, SELECT for the dbt principal only), so it never appears in dbt SQL, logs or artifacts — a test checks this; NULL stays NULL |
| phone_number, email | Bronze → Silver | Hashed for joins; Dynamic Data Masking on Silver; not in Gold |
| full_name | Silver, mart_customer360 | Dynamic Data Masking for all roles except the Customer-360 role; Power BI RLS by segment/team |
| All layers | ADLS + pool | Encryption at rest (platform default), TLS in transit, Azure AD only (no SQL logins in code), least-privilege RBAC |
| Dashboard accounts | dashboard/config | PBKDF2 passwords; 5 wrong sign-ins in 15 min → 15 min lock; recovery by one-time code (e-mail / SMS) or partial password with failures counted per user (a new code never resets them), max 5 codes per hour, no user enumeration (same page, answers and timing for unknown names); issued passwords changed at first sign-in |

The project data is synthetic (Faker), but it is handled as if it were real customer data.

Section 12

## Data Quality Framework

Checks at every layer — and what happens to a bad row.

#### 🧪 dbt tests

models/staging/_schema.yml

version: 2 models: - name: stg_customers columns: - name: customer_id tests: [unique, not_null] - name: risk_band tests: - accepted_values: {values: ['LOW', 'MEDIUM', 'HIGH']} - name: credit_score tests: - not_null - dbt_utils.accepted_range: {min_value: 300, max_value: 850} - name: dim_customer_history columns: - name: customer_sk tests: [unique, not_null] # + tests/assert_one_current_row_per_customer.sql

#### ⏱️ Source freshness

models/sources.yml

sources: - name: bronze schema: bronze loaded_at_field: ingestion_time freshness: warn_after: {count: 24, period: hour} error_after: {count: 26, period: hour} tables: - name: bronze_customers identifier: customers - name: bronze_loans identifier: loans # … all 9 tables

🧹

**Tests do not move rows.** A dbt test only passes or fails. Rejecting rows is separate SQL logic in staging: each `stg_<table>` keeps the valid rows and `stg_<table>__rejected` stores the failing rows with a `reject_reason`; quarantine cascades (a rejected customer's loans, and a rejected loan's installments and collections, are quarantined too — nothing disappears silently in a later join); the tests then run on the valid rows, and a warning test reports how many rows were quarantined. Bronze itself only checks the data contract (header, types, row counts) — it never changes or drops values.

### 12.1 — Data quality rules matrix

| Rule | Type | Applied To | Failure Action | Severity |
|---|---|---|---|---|
| `header + types = contract` | Contract | Bronze ingestion | Stop the load, alert DE | Critical |
| `row count = source` | Completeness | Bronze | Block pipeline | Critical |
| `unique + not_null(customer_id)` | Structural | stg_customers (mart_customer360 from phase 7) | Block pipeline | Critical |
| `unique(customer_sk)` + one current row per customer | Structural | dim_customer_history | Block pipeline | Critical |
| `not_null(loan_id)`, relationships(customer_sk) | Referential | fct_* → dim_customer_history | Block pipeline | Critical |
| `risk_band in (LOW, MEDIUM, HIGH)` | Domain | stg_customers | Row → stg_customers__rejected; warn | Medium |
| `accepted_range(credit_score, 300, 850)` | Range | stg_customers | Row → __rejected; warn | Medium |
| `loan_amount_egp > 0` | Business rule | stg_loans | Row → stg_loans__rejected; warn | High |
| `dpd_at_action >= 0` | Business rule | stg_collections | Row → stg_collections__rejected; warn | High |
| `freshness: warn 24 h / error 26 h` | Timeliness | All Bronze sources | Error → email + Teams | Critical |
| closed loan: overdue = 0, dpd = 0, outstanding = 0 | Business rule | fct_loans | Block pipeline | Critical |
| `0 ≤ outstanding_balance ≤ loan_amount_egp` | Business rule | fct_loans | Block pipeline | Critical |
| contiguous history, one current version | Structural | dim_customer_history, dim_limit_history | Block pipeline | Critical |
| nothing valid points at a quarantined row | Referential | stg_loans / installments / collections | Block pipeline | Critical |

Section 13

## Data Marts & Semantic Model

The Gold layer (phase 7) and the Power BI semantic model (phase 9) — both built and verified.

### 13.1 — mart_customer360 (primary deliverable)

| Column | Type | Definition |
|---|---|---|
| `customer_id` | VARCHAR | Natural key (one row per customer) |
| `full_name` | NVARCHAR | Current name (masked for non-authorised roles) |
| `current_risk_band` | VARCHAR | LOW / MEDIUM / HIGH (from the source system) |
| `current_credit_score` | INT | Latest score (300–850) |
| `current_credit_limit` | DECIMAL(16,2) | Sum of current limits across limit types |
| `open_loans_count` | INT | Open book: Active - Current, Active - Overdue, Default (NPL) |
| `total_exposure` | DECIMAL(16,2) | Sum of outstanding_balance (remaining principal) of open loans |
| `total_overdue_amount` | DECIMAL(16,2) | Sum of overdue_amount of open loans |
| `limit_utilization_pct` | DECIMAL(9,2) | 100 × total_exposure / NULLIF(current_credit_limit, 0) — NULL when there is no limit |
| `has_defaulted_loan` | BIT | 1 if any loan meets the default definition below |
| `last_updated_at` | DATETIME2 | Build time of the mart |

#### 📕 Definitions

- **Default**: a loan with `dpd ≥ 90` or `loan_status in ('Default (NPL)', 'Written Off')`.

- **Default rate** = defaulted loans ÷ disbursed loans, per disbursement cohort.

- **Outstanding balance** = remaining principal of the annuity after the installments paid (≤ loan amount; 0 when closed).

- **NPL ratio** = open balance with dpd ≥ 90 or Default (NPL) ÷ open balance (1.5% on the current data).

- **Recovery rate** = SUM(recovered_amount) ÷ SUM(amount_due) in fct_collections (the only name used for this measure).

- **Risk band**: delivered by the source system (rule: LOW ≥ 680, MEDIUM 580–679, HIGH < 580); a dbt warning test checks the band matches the score.

#### 🧩 Semantic model (Power BI, Import)

- **Built (phase 9)**: `powerbi/FinTech360.pbip`, generated as text (TMDL model + PBIR report) by `powerbi/build_model.py` / `build_report.py`

- Tables (13): Date (marked as date table), Segment, Customer (mart_customer360), the five other marts, Customer History, Limit History, Loans, Installments from Silver for the Customer 360 page, and As Of Date (no relationship: it only feeds the point-in-time measures)

- Relationships (17): single-direction one-to-many — Segment → Customer and the segment marts; Customer → histories, Loans, Installments; Date → every fact. Installments relate to Customer, not Loans, so Date never has two filter paths

- Measures (33 DAX): Total Customers, Total Portfolio, Total Overdue, Overdue %, Recovery Rate, Default Rate, NPL Ratio, On-time Rate, Avg Utilization %, Migrations worsened / improved, Arrears and Band Customers (balances: the last snapshot date of the period, never a sum of month ends), Risk Band / Credit Score / Segment / Credit Limit (as of the chosen date), …

- Row-level security: one role per segment (Mass, Affluent, Premium, SME Owner); Import mode, no DirectQuery

- Verified in Power BI Desktop: every measure = the Gold number in DuckDB; role "Segment Mass" sees only its 61,851 customers

📈

**mart_portfolio_snapshot** (BR-04/05 overdue trend): one row per month end (and the extract date) × segment × product × DPD bucket — installments_in_arrears, loans_in_arrears, arrears_amount. An installment is in arrears on date d when it was due before d and not paid by d (a partial payment counts from its paid date); a written-off loan leaves the book on oldest unpaid due date + 180 days. 6,796 rows, 70 dates; arrears 5.7 M (Dec 2021) → 246.4 M (22 Nov 2026) = the open book's overdue on the extract date (the 0.14 M left are installments due that very day).

🎚️

**mart_risk_band_trend** (risk band trend): customers by risk band × segment as of every month end and the extract date, from the SCD2 version valid that day (valid_from ≤ d < valid_to). 852 rows, 71 dates; on the extract date LOW 80,496 · MEDIUM 12,958 · HIGH 6,546 = the 100,000 current customers by band and segment (dbt test), and every customer is counted once per date.

### 13.2 — Risk migration design

Figure 10 — Risk migration: all six transitions are supported; the data has five (LOW→HIGH: 0 rows)

Section 14

## Reporting Layer — Power BI

The four Power BI dashboards (phase 9, built) and the departmental dashboard prototype.

Dashboard 1 — Executive Summary: KPI cards, portfolio by segment, customers by risk band, disbursement by cohort year, overdue % by segment

Dashboard 2 — Customer 360 (customer CUST0000001): as-of date slicer, risk band / score / segment / limit valid on that date, risk and limit history (SCD2), loans, installments, score and limit over time

Dashboard 3 — Collections Analytics: recovery rate and amount due by DPD bucket, recovered by week, portfolio arrears at month end (all and 90+ days), arrears today by DPD bucket and by product

Dashboard 4 — Risk Analytics: migrations by transition, worsened vs improved by year, default rate by product, default rate and NPL ratio by segment, credit score distribution, customers by risk band at month end

🔄

**Mode:** Import. On Azure the DAG's last data task calls the Power BI REST API to refresh the dataset after Gold passes its tests, so the dashboards always show a fully tested load. Locally (phase 8/9) the same task re-exports the model's Parquet files from the tested Gold, and Refresh in Power BI Desktop loads them. The overdue trend (BR-04/05) comes from mart_portfolio_snapshot: arrears of the open book as of every month end.

### 14.1 — Departmental dashboard prototype (built)

| Aspect | Implementation |
|---|---|
| Tool | Streamlit on the Silver layer (local, 127.0.0.1) — the same measures as the semantic model; kept for departments (Arabic, own accounts) beside the Power BI dashboards |
| Pages | Executive · Customer 360 · Lending · Collections · Risk · Retail & payments · Data quality · Users & permissions |
| Access | One file (access.yaml): departments, roles → pages, segments, governorates, names full / masked / none, export, admin |
| Row-level security | Applied in SQL on the server; a customer-level query without the user scope is refused |
| Languages | Arabic (right-to-left) and English; every text, column and chart label translated |
| Accounts | PBKDF2 passwords, forced change of issued passwords, 5 wrong → 15 min lock, recovery by code (e-mail / SMS) or partial password |
| Visuals | KPI cards, infographic tiles, gauges, treemaps, sunbursts, Sankey of risk migration, funnel, heatmaps |
| Tests | 71 dashboard + account checks (every page × role, both languages, refusals, scope, masking, account flows); 131 in the whole project |

Section 15

## Source-to-Target Mapping

Lineage from source columns to target tables.

| Source | Source Table | Key Fields | Transformation | Target | Layer |
|---|---|---|---|---|---|
| Operational DB | `customers.csv` | customer_id, full_name, risk_band, credit_score, segment, city, national_id | Cast, hash PII, quarantine, dbt snapshot | **dim_customer_history** | Silver |
| Operational DB | `customer_snapshots.csv` | customer_id, snapshot_date, credit_score, risk_band, segment | Back-fill history before go-live | **dim_customer_history** | Silver |
| Operational DB | `limits.csv` | limit_id, customer_id, limit_type, credit_limit_egp, effective_date | LEAD(effective_date) → valid_to | **dim_limit_history** | Silver |
| Operational DB | `loans.csv` | loan_id, customer_id, amounts, dates, dpd, loan_status | PIT customer_sk lookup, is_default, incremental upsert | **fct_loans** | Silver |
| Operational DB | `installments.csv` | installment_id, loan_id, due/paid dates, amounts, days_past_due | date_sk lookup, incremental | **fct_installments** | Silver |
| Operational DB | `collections.csv` | collection_id, loan_id, bucket, dpd_at_action, amounts | date_sk lookup, incremental | **fct_collections** | Silver |
| Silver | dim_customer_history + dim_limit_history + fct_loans | current rows, balances, overdue | Aggregate per customer | **mart_customer360** | Gold |
| Silver | fct_loans + fct_installments | loan state, payments | DPD, overdue, default rate by cohort | **mart_loan_performance** | Gold |
| Silver | fct_collections | bucket, amount_due, recovered_amount | Recovery rate by bucket/week | **mart_collections** | Gold |
| Silver | dim_customer_history | risk_band per version | LAG over versions → from/to, direction, steps | **mart_risk_migration** | Gold |
| Silver | fct_installments + fct_loans | due / paid dates, amounts, write-off | Unpaid as of each month end, open book | **mart_portfolio_snapshot** | Gold |
| Silver | dim_customer_history | risk_band, segment, valid_from / valid_to | Version valid at each month end | **mart_risk_band_trend** | Gold |

Section 16

## Project Roadmap

12 phases over 12 weeks; testing runs alongside development.

Figure 11 — Roadmap: 12 phases, 12 weeks, finish-to-start dependencies, continuous testing from W4

Section 17

## Risks & Mitigation Strategy

Risks with probability, impact and mitigation.

| # | Risk | Probability | Impact | Category | Mitigation |
|---|---|---|---|---|---|
| **R-01** | Data quality issues in the source (nulls, wrong types, out-of-range values) | High | High | Data Quality | Contract check at Bronze ingestion (stop on type/header errors); value rules in staging with quarantine tables; dbt tests block downstream |
| **R-02** | Source schema changes break models | Medium | High | Technical | Data contract (bronze/contract.py) stops the load; dbt contracts; CI compiles every PR |
| **R-03** | Late or missing daily extract | Medium | Medium | Operational | FileSensor waits up to 2 h then alerts; freshness warn 24 h / error 26 h; Gold not rebuilt on stale data |
| **R-04** | SCD2 logic creates two current rows for a customer | Low | Critical | Data Model | Single SCD2 mechanism (dbt snapshot); singular test 'one current row per customer' blocks the run |
| **R-05** | Azure cost overrun | Medium | Medium | Financial | SQL pool paused outside the run; AKS spot workers + scale-down; budget alert at $200 |
| **R-06** | Pipeline exceeds its window on large volumes | Low | Medium | Performance | Incremental models for the facts (loans, installments, collections); marts are small (full refresh); scale DWU for back-fills; 2 h task timeout |
| **R-07** | Slow dashboards on large Gold tables | Medium | Low | Performance | Import mode with aggregations; materialized views + result-set caching in the Dedicated pool |

Figure 12 — Risk matrix: probability × impact for the 7 risks

Section 18

## Technology Stack Summary

Every technology and why it was chosen.

| Layer | Technology | Version | Role | Why Chosen |
|---|---|---|---|---|
| Programming | **Python** | 3.11 | Data generation, ingestion, Airflow tasks | Standard; pandas, pyarrow, duckdb for local runs |
| Data generation | **Faker + pandas** | latest | Simulated operational DB (local) | Realistic data with controlled distributions |
| Raw storage | **ADLS Gen2** | — | Bronze Parquet files | Hierarchical namespace; PolyBase external tables |
| Data warehouse | **Synapse Dedicated SQL Pool** | DW100c | Silver + Gold tables; external tables over Bronze | Real tables, MERGE/UPDATE, supported by dbt-synapse; pausable to control cost |
| Transformation | **dbt Core + dbt-synapse** | 1.8 | Staging → snapshot → Silver → Gold, tests, docs | SQL-first, tested, lineage |
| SCD Type 2 | **dbt snapshots** | — | Customer history (limits: event-based model) | Built-in; no custom MERGE code |
| Incremental load | **dbt incremental** | — | Facts: unique_key + delete+insert | dbt generates the T-SQL; updated rows replace old ones |
| Orchestration | **Apache Airflow** | 2.x | The single orchestrator (ingest → dbt → BI refresh) | Standard; sensors, retries, alerts; runs on AKS |
| Data quality | **dbt tests + freshness, pytest** | — | Contract, structural, domain, timeliness | Declarative; blocks downstream on failure |
| Reporting | **Power BI** | — | Semantic model + 4 dashboards (Import) | Native Synapse connector; RLS; REST refresh |
| Source control | **GitHub + Actions** | — | Code, CI/CD | PR checks, image builds |
| Documentation | **dbt docs + GitHub Wiki** | — | Lineage site, runbooks | `dbt docs generate` + `dbt docs serve` |

Section 19

## Glossary

Terms used in this document.

| Term | Definition |
|---|---|
| **C4 Model** | Hierarchical architecture diagrams by Simon Brown: Context, Container, Component, Code |
| **Medallion Architecture** | Layered design: Bronze (raw), Silver (cleaned, historised), Gold (business-ready) |
| **SCD Type 2** | Slowly Changing Dimension Type 2 — keeps history by adding a new row per change with validity dates |
| **Customer 360** | One complete view of a customer: profile, risk, limits, loans, collections |
| **DPD** | Days Past Due — days a payment is overdue |
| **Default** | Loan with DPD ≥ 90 or status Default (NPL) / Written Off |
| **Recovery Rate** | Recovered amount ÷ amount due in collections |
| **DAG** | Directed Acyclic Graph — an Airflow pipeline |
| **dbt** | data build tool — SQL transformation framework with tests and documentation |
| Term | Definition |
|---|---|
| **ADLS Gen2** | Azure Data Lake Storage Gen2 — hierarchical-namespace file storage |
| **Dedicated SQL Pool** | Synapse's provisioned data warehouse (tables, MERGE, DWU scaling, pausable) |
| **PolyBase external table** | A table definition in the pool that reads Parquet files in ADLS |
| **AKS** | Azure Kubernetes Service — runs Airflow and dbt containers |
| **Mart** | Gold table built for one business domain |
| **PIT** | Point-in-time — the state of the data on a past date |
| **Risk Migration** | A change of risk band (LOW/MEDIUM/HIGH) in either direction |
| **Quarantine** | Rows that fail a rule, kept with a reason in a *__rejected model |
| **ELT** | Extract-Load-Transform: load raw first, transform in the warehouse |

FinTech Customer 360 Lakehouse Platform — Architecture Design Document (C4 Model) · DEPI — Data Engineering Track Version 1.2 · November 2026 · Academic — DEPI internal use
