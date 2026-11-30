DEPI Graduation Project · Data Engineering Track

# FinTech Customer 360° Lakehouse Platform

Architecture Design Document — C4 Model & Technical Specification

Document Version

v1.1 — revised after technical review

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

🐍 Python 3.11🔵 Azure Data Lake Gen2
⚡ Azure Synapse Dedicated SQL Pool🔄 Apache Airflow 2.x
📐 dbt Core 1.7 + dbt-synapse🗄️ T-SQL
📊 Power BI (Import)🐙 GitHub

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

Build a data platform on **Microsoft Azure** that consolidates customer, account, card, loan, installment, collection
and credit-limit data from the operational system, applies the medallion pattern (Bronze → Silver → Gold) and delivers a Customer 360
view to business users in Power BI.

  

It provides **point-in-time analytics**, **history through SCD Type 2** and **risk-migration monitoring**.

#### 🏗️ Architectural Approach

**Bronze** is raw Parquet in ADLS Gen2; **Silver** and **Gold** are tables in an Azure Synapse
**Dedicated SQL Pool**, built by **dbt** (staging, snapshots, Silver dimensions/facts, Gold marts and tests).
**Apache Airflow** on AKS orchestrates every step, including ingestion and the Power BI refresh.

  

The pattern is the medallion design popularised by lakehouse platforms; this stack uses plain Parquet files (no Delta Lake / Spark).

📌

**Architecture style:**
the C4 Model — Level 1 System Context (§3), Level 2 Containers (§4), Level 3 Components and Level 4 Code (§5, with the code listings in §8 and §12).

Section 02

## Business Requirements & KPIs

What the business needs and how success is measured.

| # | Business Requirement | Priority | Addressed By | KPI |
| --- | --- | --- | --- | --- |
| **BR-01** | Track customer attribute history: **full name, risk band, credit score, segment** (credit-limit history: BR-07) | Critical | customer\_history\_snapshot (dbt snapshot) → dim\_customer\_history | 100% of changes captured |
| **BR-02** | Point-in-time reporting — customer state at any past date | Critical | valid\_from / valid\_to on SCD2 dimensions | PIT query < 5 s |
| **BR-03** | Customer 360 — one row per customer with all KPIs | Critical | mart\_customer360 (Gold) | 100% of customers present |
| **BR-04** | Loan portfolio performance (DPD, overdue trend, tenor, default rate) | High | fct\_loans, fct\_installments → mart\_loan\_performance | Daily refresh, reconciles to source |
| **BR-05** | Collections analytics — DPD buckets, **recovery rate**, overdue trend | High | fct\_collections → mart\_collections | Recovery rate tracked weekly |
| **BR-06** | Risk migration — every band change, incl. direct jumps (High→Low, Low→High) | High | int\_customer\_risk\_changes → mart\_risk\_migration | Transitions counted monthly |
| **BR-07** | Credit-limit history — every limit change with effective dates | Medium | dim\_limit\_history (SCD2 from limit events) | Zero missed limit events |
| **BR-08** | Pipeline reliability and freshness monitoring | Medium | dbt tests + source freshness + Airflow alerts | Success >95%, freshness <24h |

📏

**Freshness SLA (one rule used everywhere):**
Gold reflects the previous day's extract by 06:00. dbt source freshness warns when Bronze is older than **24 h** and errors after
**26 h** (one missed daily load plus the 2-hour file-sensor window).

Section 03

## C4 Level 1 — System Context Diagram

Who uses the platform and which external systems it depends on.

Figure 1 — C4 Level 1: the platform, its four user groups and three external systems

#### 👥 Users

* **Business Analyst** — executive dashboards
* **Risk Manager** — risk migration and score trends
* **Collections Team** — DPD buckets and recovery rate
* **Data Engineer** — builds and operates the pipeline

#### 🔌 External systems

* **Operational source system** — the source of truth. In this project it is *simulated*: a local Faker generator
  builds an SQLite operational database (`fintech_source.db`) that exports one CSV set per day.
* **Power BI Service** — semantic model and dashboards (Import).
* **GitHub** — code and CI/CD.

Section 04

## C4 Level 2 — Container Diagram

The deployable units, where each layer lives, and who triggers whom.

Figure 2 — C4 Level 2: data flows (solid) and control flows (dashed) between containers

| Container | Technology | Responsibility |
| --- | --- | --- |
| Data Generator + Operational DB | Python/Faker, SQLite (local, outside Azure) | Simulated source of truth; exports the daily CSV extract |
| Apache Airflow | Airflow 2.x on AKS | The only orchestrator: sensors, ingestion task, dbt runs, pool resume/pause, Power BI refresh |
| Ingestion task | Python (runs inside an Airflow worker) | Reads the extract, checks the contract, writes Bronze Parquet to ADLS |
| ADLS Gen2 | Storage account, container `bronze` | Bronze files only (raw, immutable) |
| Synapse Dedicated SQL Pool | DW100c, T-SQL | Schema `bronze` = external tables over ADLS; `silver` and `gold` = tables |
| dbt Core | dbt 1.7 + dbt-synapse (AKS pod) | Builds and tests every Silver/Gold model in the pool |
| Power BI Service | Semantic model, Import mode | Dashboards; refreshed by the DAG after Gold succeeds |

Section 05

## C4 Level 3 & 4 — Components and Code

Inside the dbt container, and the code level.

### 5.1 — dbt container: components

Figure 3 — C4 Level 3: dbt components and the order the DAG runs them

### 5.2 — Code level (C4 Level 4)

For a SQL transformation project the code level is the dbt code itself. The two key listings are
the snapshot configuration and the dimension built on it (§8), and the test definitions (§12). File layout:

dbt project layout

```
models/sources.yml                 # 9 bronze sources + freshness
models/staging/stg_*.sql           # clean, cast, hash PII, valid rows only
models/staging/stg_*__rejected.sql # quarantine: failing rows + reason
snapshots/customer_history_snapshot.sql
models/silver/dim_customer_history.sql, dim_limit_history.sql, fct_loans.sql,
              fct_installments.sql, fct_collections.sql, int_customer_risk_changes.sql
models/marts/mart_customer360.sql, mart_loan_performance.sql, mart_collections.sql, mart_risk_migration.sql
seeds/dim_date.csv, seeds/risk_band_rules.csv
macros/hash_pii.sql, pit_lookup.sql, safe_divide.sql
tests/assert_one_current_row_per_customer.sql
```

Section 06

## Medallion Lakehouse Architecture

Where each layer lives and what it guarantees.

Figure 5 — Medallion layers: Bronze files in ADLS, Silver and Gold tables in the Dedicated SQL Pool, Power BI on Gold

#### 🥉 Bronze — ADLS Gen2

* Parquet files (snappy, readable by PolyBase), one folder per table
* Partitioned by `extract_date` (the daily extract; named so because
  customer\_snapshots has its own `snapshot_date` column)
* Audit columns: `ingestion_time`, `source_file`, `batch_id`, `extract_date`
* Zero transformation: only typed by the data contract; a contract break stops the load
* Immutable: a loaded partition is never rewritten (replayable)

#### 🥈 Silver — Dedicated SQL Pool

* Staging views (clean, cast, PII hashed) + quarantine models
* SCD2: dim\_customer\_history (snapshot), dim\_limit\_history (limit events)
* dim\_date (seed)
* Facts: fct\_loans, fct\_installments, fct\_collections
* Tested by dbt before Gold is built

#### 🥇 Gold — Dedicated SQL Pool

* mart\_customer360 (primary deliverable)
* mart\_loan\_performance
* mart\_collections
* mart\_risk\_migration
* Read by the Power BI semantic model (Import)

Section 07

## Data Model — Dimensional Design (Star Schema)

Silver is a star schema with SCD2 dimensions; facts join dimensions only on surrogate keys.

Figure 6 — Star schema: three facts, conformed dimensions, PIT range join for limits

### 7.1 — Key table specifications

| Table | Type | Layer | Key Columns | Rows (current data) | Load Method |
| --- | --- | --- | --- | --- | --- |
| **dim\_customer\_history** | SCD2 dimension | Silver | customer\_sk (= dbt\_scd\_id), customer\_id, valid\_from, valid\_to, is\_current | 370,898 versions (100K current) | dbt snapshot (check) + back-fill from customer\_snapshots |
| **dim\_limit\_history** | SCD2 dimension | Silver | limit\_sk, customer\_id, limit\_type, credit\_limit\_egp, valid\_from, valid\_to | 220K | Built from limit events: valid\_to = next effective\_date (LEAD) |
| **dim\_date** | Static dimension | Silver | date\_sk, full\_date, year, quarter, month, week | 9,496 (2021-2046, longest loans mature 2046) | dbt seed |
| **fct\_loans** | Fact (accumulating) | Silver | loan\_id, customer\_sk, disbursement\_date\_sk, balance, dpd, status | 123K | Incremental, unique\_key = loan\_id, delete+insert (updates replace the row) |
| **fct\_installments** | Fact (transaction) | Silver | installment\_id, loan\_id, customer\_sk, due/paid date\_sk | 2.6M | Incremental, unique\_key = installment\_id |
| **fct\_collections** | Fact (transaction) | Silver | collection\_id, loan\_id, customer\_sk, collection\_date\_sk, bucket | 41K | Incremental, unique\_key = collection\_id |
| **mart\_customer360** | Gold mart | Gold | customer\_id, current risk, limit, exposure, overdue | 100K | Full refresh daily |
| **mart\_risk\_migration** | Gold mart | Gold | customer\_id, from\_risk, to\_risk, migration\_date, direction, steps | grows with changes | Full refresh daily |

🔑

**Join rules:** facts store the
`customer_sk` of the customer version valid on the fact date (looked up once at load with `valid_from ≤ date < valid_to`),
so joins never fan out. `dim_limit_history` is not joined to facts on `customer_id`: marts use its current rows
(summed per customer across limit types) and PIT questions use the same date-range condition.

Section 08

## SCD Type 2 — Historical Tracking Design

One mechanism: dbt snapshots. No hand-written MERGE.

Figure 7 — SCD2 steps and the resulting rows for one customer

#### 📐 Snapshot configuration

snapshots/customer\_history\_snapshot.sql

```
{% snapshot customer_history_snapshot %}
  {{ config(
      target_schema = 'silver',
      unique_key    = 'customer_id',
      strategy      = 'check',
      check_cols    = ['full_name', 'risk_band', 'credit_score', 'segment'],
      invalidate_hard_deletes = true
  ) }}
  select customer_id, full_name, risk_band, credit_score, segment, city
  from {{ ref('stg_customers') }}
{% endsnapshot %}
-- dbt adds: dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to
-- current row: dbt_valid_to IS NULL (dbt 1.7)
```

#### 🧱 Dimension on top of the snapshot

models/silver/dim\_customer\_history.sql

```
select
    dbt_scd_id                                   as customer_sk,
    customer_id, full_name, risk_band, credit_score, segment, city,
    dbt_valid_from                               as valid_from,
    coalesce(dbt_valid_to, '9999-12-31')      as valid_to,
    case when dbt_valid_to is null then 1 else 0 end as is_current
from {{ ref('customer_history_snapshot') }}
union all   -- history before go-live, from the monthly customer_snapshots
select * from {{ ref('int_customer_backfill') }}
```

#### Rules

* **Tracked columns** (the same list in BR-01, the snapshot and the star schema): `full_name, risk_band, credit_score, segment`.
  `credit_limit` is *not* a customers column — it lives in `limits.csv` and is historised by `dim_limit_history`.
* **Intervals are half-open** `[valid_from, valid_to)`: the closed row's valid\_to equals the new row's valid\_from, so every date maps to exactly one version.
* **NULL-safe change detection** is done by the check strategy itself (no `<>` comparisons in our code).
* **Surrogate key** = `dbt_scd_id` (generated by dbt for every version); back-filled versions get a hash of (customer\_id, valid\_from).
* **valid\_from** of a snapshot version is the time of the daily snapshot run (T+1). At go-live, if the last back-filled
  month equals the first snapshot version, the two are merged into one version (no false change at the seam).
* **Limits**: limits.csv is already an event log with `effective_date`, so dim\_limit\_history is derived with
  `LEAD(effective_date) OVER (PARTITION BY customer_id, limit_type ORDER BY effective_date)` — a snapshot would only see today's state.
* **Test**: exactly one current row per customer\_id (singular test) — guards risk R-04.

Section 09

## dbt Model Lineage & Structure

How every Bronze source reaches the Gold marts.

Figure 8 — dbt lineage: all three facts, both SCD2 dimensions and the date seed are produced by named models

| Folder | Materialization | Schema | Models |
| --- | --- | --- | --- |
| staging | view | silver | stg\_customers, stg\_customer\_snapshots, stg\_limits, stg\_loans, stg\_installments, stg\_collections, stg\_accounts, stg\_cards, stg\_transactions (+ \*\_\_rejected tables) |
| snapshots | snapshot | silver | customer\_history\_snapshot |
| silver | table / incremental | silver | dim\_customer\_history, dim\_limit\_history, fct\_loans, fct\_installments, fct\_collections; int\_customer\_backfill, int\_customer\_risk\_changes (ephemeral) |
| seeds | seed | silver | dim\_date, risk\_band\_rules |
| marts | table | gold | mart\_customer360, mart\_loan\_performance, mart\_collections, mart\_risk\_migration |

Section 10

## Airflow DAG — Orchestration Design

One DAG, in dependency order; Airflow is the only orchestrator.

Figure 4 — DAG fintech\_customer360: 11 tasks, staging before snapshot, pool paused at the end

| Task | Operator | Purpose |
| --- | --- | --- |
| wait\_for\_extract | FileSensor (timeout 2 h, then alert) | Wait for the day's 9 CSV files |
| ingest\_bronze | PythonOperator / KubernetesPodOperator | bronze/ingest\_bronze.py → ADLS, extract\_date = {{ ds }} |
| bronze\_contract\_checks | BashOperator (pytest) | Row counts vs source, audit columns, keys, foreign keys |
| resume\_sql\_pool / pause\_sql\_pool | Azure Synapse operator | Pay for the pool only while the DAG runs (pause uses trigger\_rule=all\_done) |
| dbt\_source\_freshness | BashOperator | dbt source freshness (warn 24 h, error 26 h) |
| dbt\_build\_staging → dbt\_snapshot → dbt\_build\_silver → dbt\_build\_gold | BashOperator (dbt) | Run + test each layer; a failing test stops downstream |
| refresh\_powerbi | Power BI REST API (dataset refresh) | Import-mode refresh after Gold succeeds |

Section 11

## Azure Infrastructure, Security & PII

Services, sizing and how personal data is protected.

Figure 9 — Azure resource group (Dev/Test), services and estimated monthly cost

### 11.1 — Azure services

| Azure Service | Purpose | SKU / Tier | Config |
| --- | --- | --- | --- |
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
| --- | --- | --- |
| national\_id | Bronze only | Never leaves Bronze in clear: stg\_customers keeps `national_id_hash` = SHA2\_256(salt + id), salt in Key Vault |
| phone\_number, email | Bronze → Silver | Hashed for joins; Dynamic Data Masking on Silver; not in Gold |
| full\_name | Silver, mart\_customer360 | Dynamic Data Masking for all roles except the Customer-360 role; Power BI RLS by segment/team |
| All layers | ADLS + pool | Encryption at rest (platform default), TLS in transit, Azure AD only (no SQL logins in code), least-privilege RBAC |

The project data is synthetic (Faker), but it is handled as if it were real customer data.

Section 12

## Data Quality Framework

Checks at every layer — and what happens to a bad row.

#### 🧪 dbt tests

models/staging/\_schema.yml

```
version: 2
models:
  - name: stg_customers
    columns:
      - name: customer_id
        tests: [unique, not_null]
      - name: risk_band
        tests:
          - accepted_values: {values: ['LOW', 'MEDIUM', 'HIGH']}
      - name: credit_score
        tests:
          - not_null
          - dbt_utils.accepted_range:
              {min_value: 300, max_value: 850}
  - name: dim_customer_history
    columns:
      - name: customer_sk
        tests: [unique, not_null]
# + tests/assert_one_current_row_per_customer.sql
```

#### ⏱️ Source freshness

models/sources.yml

```
sources:
  - name: bronze
    schema: bronze
    loaded_at_field: ingestion_time
    freshness:
      warn_after:  {count: 24, period: hour}
      error_after: {count: 26, period: hour}
    tables:
      - name: bronze_customers
        identifier: customers
      - name: bronze_loans
        identifier: loans
      # … all 9 tables
```

🧹

**Tests do not move rows.** A dbt test only
passes or fails. Rejecting rows is separate SQL logic in staging: each `stg_<table>` keeps the valid rows and
`stg_<table>__rejected` stores the failing rows with a `reject_reason`; the tests then run on the valid rows, and a
warning test reports how many rows were quarantined. Bronze itself only checks the data contract (header, types, row counts) — it never
changes or drops values.

### 12.1 — Data quality rules matrix

| Rule | Type | Applied To | Failure Action | Severity |
| --- | --- | --- | --- | --- |
| `header + types = contract` | Contract | Bronze ingestion | Stop the load, alert DE | Critical |
| `row count = source` | Completeness | Bronze | Block pipeline | Critical |
| `unique + not_null(customer_id)` | Structural | stg\_customers, mart\_customer360 | Block pipeline | Critical |
| `unique(customer_sk)` + one current row per customer | Structural | dim\_customer\_history | Block pipeline | Critical |
| `not_null(loan_id)`, relationships(customer\_sk) | Referential | fct\_\* → dim\_customer\_history | Block pipeline | Critical |
| `risk_band in (LOW, MEDIUM, HIGH)` | Domain | stg\_customers | Row → stg\_customers\_\_rejected; warn | Medium |
| `accepted_range(credit_score, 300, 850)` | Range | stg\_customers | Row → \_\_rejected; warn | Medium |
| `loan_amount_egp > 0` | Business rule | stg\_loans | Row → stg\_loans\_\_rejected; warn | High |
| `dpd_at_action >= 0` | Business rule | stg\_collections | Row → stg\_collections\_\_rejected; warn | High |
| `freshness: warn 24 h / error 26 h` | Timeliness | All Bronze sources | Error → email + Teams | Critical |

Section 13

## Data Marts & Semantic Model

What Gold contains and the Power BI model built on it.

### 13.1 — mart\_customer360 (primary deliverable)

| Column | Type | Definition |
| --- | --- | --- |
| `customer_id` | VARCHAR | Natural key (one row per customer) |
| `full_name` | NVARCHAR | Current name (masked for non-authorised roles) |
| `current_risk_band` | VARCHAR | LOW / MEDIUM / HIGH (from the source system) |
| `current_credit_score` | INT | Latest score (300–850) |
| `current_credit_limit` | DECIMAL(16,2) | Sum of current limits across limit types |
| `active_loans_count` | INT | Loans with status Active - Current / Active - Overdue |
| `total_exposure` | DECIMAL(16,2) | Sum of outstanding\_balance of active loans |
| `total_overdue_amount` | DECIMAL(16,2) | Sum of overdue\_amount |
| `limit_utilization_pct` | DECIMAL(7,2) | 100 × total\_exposure / NULLIF(current\_credit\_limit, 0) — NULL when there is no limit |
| `has_defaulted_loan` | BIT | 1 if any loan meets the default definition below |
| `last_updated_at` | DATETIME2 | Build time of the mart |

#### 📕 Definitions

* **Default**: a loan with `dpd ≥ 90` or `loan_status in ('Default (NPL)', 'Written Off')`.
* **Default rate** = defaulted loans ÷ disbursed loans, per disbursement cohort.
* **Recovery rate** = SUM(recovered\_amount) ÷ SUM(amount\_due) in fct\_collections (the only name used for this measure).
* **Risk band**: delivered by the source system (rule: LOW ≥ 680, MEDIUM 580–679, HIGH < 580); a dbt warning test checks the band matches the score.

#### 🧩 Semantic model (Power BI, Import)

* Tables: the four marts + dim\_date (marked as date table) + a current-customer dimension
* Relationships: single-direction, one-to-many from dimensions to marts on surrogate keys / date\_sk
* Measures (DAX): Total Customers, Total Portfolio, Total Overdue, Overdue %, Recovery Rate, Default Rate, NPL Ratio, Avg Utilization %, Migrations (worsened / improved)
* Row-level security by customer segment; refreshed by the DAG (no DirectQuery)

### 13.2 — Risk migration design

Figure 10 — Risk migration: all six transitions, including direct LOW↔HIGH jumps

Section 14

## Reporting Layer — Power BI

Four dashboards on the semantic model.

#### Dashboard 1: Executive Summary

Total Customers · Total Portfolio · Total Overdue · Recovery Rate · Default Rate

#### Dashboard 2: Customer 360

Profile · Risk History · Limit History · Loan & Installment History (single customer, PIT slicer)

#### Dashboard 3: Collections Analytics

Bucket Distribution · DPD Analysis · Recovery Rate by bucket · Overdue Trend

#### Dashboard 4: Risk Analytics

Risk Migration (worsened/improved) · Score Distribution · Default Analysis (by cohort, product, segment) · Risk Band Trend

🔄

**Mode:** Import. The DAG's last data task
calls the Power BI REST API to refresh the dataset after Gold passes its tests, so the dashboards always show a fully tested load.

Section 15

## Source-to-Target Mapping

Lineage from source columns to target tables.

| Source | Source Table | Key Fields | Transformation | Target | Layer |
| --- | --- | --- | --- | --- | --- |
| Operational DB | `customers.csv` | customer\_id, full\_name, risk\_band, credit\_score, segment, city, national\_id | Cast, hash PII, quarantine, dbt snapshot | **dim\_customer\_history** | Silver |
| Operational DB | `customer_snapshots.csv` | customer\_id, snapshot\_date, credit\_score, risk\_band, segment | Back-fill history before go-live | **dim\_customer\_history** | Silver |
| Operational DB | `limits.csv` | limit\_id, customer\_id, limit\_type, credit\_limit\_egp, effective\_date | LEAD(effective\_date) → valid\_to | **dim\_limit\_history** | Silver |
| Operational DB | `loans.csv` | loan\_id, customer\_id, amounts, dates, dpd, loan\_status | PIT customer\_sk lookup, is\_default, incremental upsert | **fct\_loans** | Silver |
| Operational DB | `installments.csv` | installment\_id, loan\_id, due/paid dates, amounts, days\_past\_due | date\_sk lookup, incremental | **fct\_installments** | Silver |
| Operational DB | `collections.csv` | collection\_id, loan\_id, bucket, dpd\_at\_action, amounts | date\_sk lookup, incremental | **fct\_collections** | Silver |
| Silver | dim\_customer\_history + dim\_limit\_history + fct\_loans | current rows, balances, overdue | Aggregate per customer | **mart\_customer360** | Gold |
| Silver | fct\_loans + fct\_installments | loan state, payments | DPD, overdue, default rate by cohort | **mart\_loan\_performance** | Gold |
| Silver | fct\_collections | bucket, amount\_due, recovered\_amount | Recovery rate by bucket/week | **mart\_collections** | Gold |
| Silver | dim\_customer\_history | risk\_band per version | LAG over versions → from/to, direction, steps | **mart\_risk\_migration** | Gold |

Section 16

## Project Roadmap

12 phases over 12 weeks; testing runs alongside development.

Figure 11 — Roadmap: 12 phases, 12 weeks, finish-to-start dependencies, continuous testing from W4

Section 17

## Risks & Mitigation Strategy

Risks with probability, impact and mitigation.

| # | Risk | Probability | Impact | Category | Mitigation |
| --- | --- | --- | --- | --- | --- |
| **R-01** | Data quality issues in the source (nulls, wrong types, out-of-range values) | High | High | Data Quality | Contract check at Bronze ingestion (stop on type/header errors); value rules in staging with quarantine tables; dbt tests block downstream |
| **R-02** | Source schema changes break models | Medium | High | Technical | Data contract (bronze/contract.py) stops the load; dbt contracts; CI compiles every PR |
| **R-03** | Late or missing daily extract | Medium | Medium | Operational | FileSensor waits up to 2 h then alerts; freshness warn 24 h / error 26 h; Gold not rebuilt on stale data |
| **R-04** | SCD2 logic creates two current rows for a customer | Low | Critical | Data Model | Single SCD2 mechanism (dbt snapshot); singular test 'one current row per customer' blocks the run |
| **R-05** | Azure cost overrun | Medium | Medium | Financial | SQL pool paused outside the run; AKS spot workers + scale-down; budget alert at $200 |
| **R-06** | Pipeline exceeds its window on large volumes | Low | Medium | Performance | Incremental models for large facts (installments, transactions); marts are small (full refresh); scale DWU for back-fills; 2 h task timeout |
| **R-07** | Slow dashboards on large Gold tables | Medium | Low | Performance | Import mode with aggregations; materialized views + result-set caching in the Dedicated pool |

Figure 12 — Risk matrix: probability × impact for the 7 risks

Section 18

## Technology Stack Summary

Every technology and why it was chosen.

| Layer | Technology | Version | Role | Why Chosen |
| --- | --- | --- | --- | --- |
| Programming | **Python** | 3.11 | Data generation, ingestion, Airflow tasks | Standard; pandas, pyarrow, duckdb for local runs |
| Data generation | **Faker + pandas** | latest | Simulated operational DB (local) | Realistic data with controlled distributions |
| Raw storage | **ADLS Gen2** | — | Bronze Parquet files | Hierarchical namespace; PolyBase external tables |
| Data warehouse | **Synapse Dedicated SQL Pool** | DW100c | Silver + Gold tables; external tables over Bronze | Real tables, MERGE/UPDATE, supported by dbt-synapse; pausable to control cost |
| Transformation | **dbt Core + dbt-synapse** | 1.7 | Staging → snapshot → Silver → Gold, tests, docs | SQL-first, tested, lineage |
| SCD Type 2 | **dbt snapshots** | — | Customer history (limits: event-based model) | Built-in; no custom MERGE code |
| Incremental load | **dbt incremental** | — | Facts: unique\_key + delete+insert | dbt generates the T-SQL; updated rows replace old ones |
| Orchestration | **Apache Airflow** | 2.x | The single orchestrator (ingest → dbt → BI refresh) | Standard; sensors, retries, alerts; runs on AKS |
| Data quality | **dbt tests + freshness, pytest** | — | Contract, structural, domain, timeliness | Declarative; blocks downstream on failure |
| Reporting | **Power BI** | — | Semantic model + 4 dashboards (Import) | Native Synapse connector; RLS; REST refresh |
| Source control | **GitHub + Actions** | — | Code, CI/CD | PR checks, image builds |
| Documentation | **dbt docs + GitHub Wiki** | — | Lineage site, runbooks | `dbt docs generate` + `dbt docs serve` |

Section 19

## Glossary

Terms used in this document.

| Term | Definition |
| --- | --- |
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
| --- | --- |
| **ADLS Gen2** | Azure Data Lake Storage Gen2 — hierarchical-namespace file storage |
| **Dedicated SQL Pool** | Synapse's provisioned data warehouse (tables, MERGE, DWU scaling, pausable) |
| **PolyBase external table** | A table definition in the pool that reads Parquet files in ADLS |
| **AKS** | Azure Kubernetes Service — runs Airflow and dbt containers |
| **Mart** | Gold table built for one business domain |
| **PIT** | Point-in-time — the state of the data on a past date |
| **Risk Migration** | A change of risk band (LOW/MEDIUM/HIGH) in either direction |
| **Quarantine** | Rows that fail a rule, kept with a reason in a \*\_\_rejected model |
| **ELT** | Extract-Load-Transform: load raw first, transform in the warehouse |

FinTech Customer 360 Lakehouse Platform — Architecture Design Document (C4 Model) · DEPI — Data Engineering Track  
Version 1.1 · November 2026 · Academic — DEPI internal use
