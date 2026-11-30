DEPI Graduation Project · Data Engineering Track

# FinTech Customer 360° Lakehouse Platform

Architecture Design Document — C4 Model & Technical Specification

Document Version

v1.0 — Final

Date

November 2026

Classification

Academic / Public

Program

DEPI AI & Data Engineering

Methodology

C4 Model (Simon Brown)

Status

✅ Approved for Review

Technology Stack

🐍 Python 3.11 🔵 Azure Data Lake Gen2 ⚡ Azure Synapse Analytics 🔄 Apache Airflow 2.x 📐 dbt Core 🗄️ SQL / T-SQL 📊 Power BI 🐙 GitHub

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

C4 Level 3 — Component Diagrams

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

Azure Infrastructure Architecture

12

Data Quality Framework

13

Semantic Layer & Data Marts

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

Section 01

## Executive Summary

A unified, cloud-native data platform that provides a 360° view of every FinTech customer — their history, risk profile, loan performance, and collections exposure — in near real-time.

4

Source Domains

3

Lakehouse Layers

\<24h

Data Freshness SLA

>95%

Pipeline Reliability

#### 🎯 Project Mission

Build an enterprise-grade data lakehouse on **Microsoft Azure** that consolidates FinTech customer data from multiple operational systems, applies medallion architecture (Bronze → Silver → Gold), and delivers a Customer 360 view to business stakeholders via Power BI dashboards.

The platform enables **point-in-time analytics**, **historical tracking via SCD Type 2**, and **risk migration monitoring** — critical capabilities for any modern financial institution.

#### 🏗️ Architectural Approach

The architecture follows the **Medallion Lakehouse pattern** (Delta Lake concept applied to Azure), combined with the **C4 Model** for documentation clarity across all abstraction levels.

**dbt** serves as the transformation backbone, handling staging, intermediate business logic, SCD snapshots, and gold-layer marts. **Apache Airflow** orchestrates the full pipeline end-to-end. All infrastructure runs on **Microsoft Azure**.

📌

**Architecture Style:** This document follows the **C4 Model by Simon Brown** — four levels of abstraction: System Context → Container → Component → Code. Each level progressively reveals more technical detail, allowing different stakeholders to consume the right level of information.

Section 02

## Business Requirements & KPIs

What the business needs to achieve and how we measure success.

| # | Business Requirement | Priority | Addressed By | KPI |
| --- | --- | --- | --- | --- |
| **BR-01** | Track full customer attribute history (name, risk band, credit limit changes) | Critical | SCD Type 2 via dbt Snapshots | 100% historical record coverage |
| **BR-02** | Point-in-time reporting — query customer state at any past date | Critical | Silver Layer with valid_from / valid_to columns | Query latency \< 5s for PIT queries |
| **BR-03** | Unified Customer 360 view — single record per customer with all KPIs | Critical | mart_customer360 (Gold Layer) | 100% customer completeness in mart |
| **BR-04** | Loan portfolio performance analytics (DPD, overdue trend, tenor) | High | mart_loan_performance, Fact Loans | Daily refresh, accuracy > 99% |
| **BR-05** | Collections analytics — DPD buckets, recovery rate, overdue trend | High | mart_collections | Recovery rate tracked weekly |
| **BR-06** | Risk migration tracking (Low→Medium, Medium→High, High→Low) | High | mart_risk_migration, int_customer_risk | Transition count tracked monthly |
| **BR-07** | Credit limit history — track every limit change with effective dates | Medium | Dim Limit History (SCD2) | Zero missed limit events |
| **BR-08** | Pipeline reliability and data freshness monitoring | Medium | dbt Tests + Freshness Checks + Airflow Alerts | Pipeline success >95%, freshness \<24h |

### Success Metrics Dashboard

💯

100%

Historical Tracking Coverage

🎯

>95%

Pipeline Success Rate

⚡

\<24h

Data Freshness SLA

🛡️

360°

Customer View Completeness

Section 03

## C4 Level 1 — System Context Diagram

The highest-level view: who interacts with the system, and what external systems it depends on.

ℹ️

**C4 Level 1 — System Context:** Shows the FinTech Customer 360 Platform as a single box in the center, surrounded by its users (people) and the external systems it integrates with. No internal details are visible at this level.

Figure 1 — C4 Level 1: System Context — FinTech Customer 360 Lakehouse Platform and its actors

#### 👥 System Users

- 🔵 **Business Analyst** — Power BI consumers, executive dashboards
- 🛡️ **Risk Manager** — credit risk & score migration monitoring
- ⚙️ **Data Engineer** — pipeline development, dbt model maintenance
- 📋 **Collections Team** — DPD buckets, recovery rate tracking

#### 🔌 External System Integrations

- 📂 **Operational Database** — Source of truth for Customers, Loans, Collections, Limits (CSV / API)
- 📊 **Microsoft Power BI** — Consumption layer; reads from Gold / Semantic layer
- 🐙 **GitHub** — Source control for dbt models, Airflow DAGs, Python scripts

Section 04

## C4 Level 2 — Container Diagram

Zoom into the platform: the deployable units (containers) that make up the system and how they communicate.

ℹ️

**C4 Level 2 — Container:** A "container" is any deployable unit — an application, database, service, or storage. Each container runs separately and communicates over well-defined interfaces (APIs, file storage, SQL connections).

Figure 2 — C4 Level 2: Container Diagram — All deployable components of the FinTech Customer 360 Platform

Section 05

## C4 Level 3 — Component Diagrams

Zoom into the dbt Transformation Engine container to reveal its internal components and data model layers.

### 5.1 — dbt Container: Internal Components

Figure 3 — C4 Level 3: dbt Internal Components — 4 transformation layers from staging to gold marts

### 5.2 — Airflow Container: DAG Components

Figure 4 — Airflow DAG: 8-step sequential pipeline with estimated task durations

Section 06

## Medallion Lakehouse Architecture

The Bronze → Silver → Gold pattern applied to Azure infrastructure, with clear responsibilities and data contracts at each layer.

Figure 5 — Medallion Architecture: Bronze (raw) → Silver (SCD2 history) → Gold (business marts) → Power BI

#### 🥉 Bronze Layer

**Purpose:** Immutable raw copy. Never overwritten.

- Parquet / Delta format on ADLS Gen2
- Partitioned by `snapshot_date`
- Audit columns: `ingestion_time`, `source_file`
- Zero transformation applied
- Full historical replay capability

#### 🥈 Silver Layer

**Purpose:** Cleaned, historized, business-rule-applied data.

- SCD Type 2 for Customers & Limits
- Data quality validated by dbt tests
- Point-in-time query capability
- Fact tables (Loans, Collections, Installments)
- Synapse SQL Pool storage

#### 🥇 Gold Layer

**Purpose:** Business-ready aggregated marts. Consumer-facing.

- mart_customer360 (most critical)
- mart_loan_performance
- mart_collections
- mart_risk_migration
- Directly consumed by Power BI

Section 07

## Data Model — Dimensional Design (Star Schema)

The Silver layer follows a Star Schema with Slowly Changing Dimensions (SCD2) for historical accuracy.

Figure 6 — Star Schema: fct_loans at center, with SCD2 dimensions and date dimension

### 7.1 — Key Table Specifications

| Table | Type | Layer | Key Columns | Row Estimate | Update Method |
| --- | --- | --- | --- | --- | --- |
| **dim_customer_history** | SCD2 Dimension | Silver | customer_sk, customer_id, valid_from, valid_to, is_current | \~500K rows/yr | dbt snapshot + MERGE |
| **dim_limit_history** | SCD2 Dimension | Silver | limit_sk, customer_id, credit_limit, valid_from, valid_to | \~200K rows/yr | dbt snapshot + MERGE |
| **dim_date** | Static Dimension | Silver | date_sk, full_date, year, quarter, month, week | \~3,650 rows | One-time seed |
| **fct_loans** | Fact Table | Silver | loan_id, customer_sk, date_sk, loan_amount, dpd, status | \~1M rows | Incremental load |
| **fct_collections** | Fact Table | Silver | collection_id, loan_id, amount, bucket, dpd | \~500K rows | Incremental load |
| **fct_installments** | Fact Table | Silver | installment_id, loan_id, due_date, paid_date, amount | \~5M rows | Incremental load |
| **mart_customer360** | Gold Mart | Gold | customer_id, credit_score, risk_band, active_loans, total_exposure, overdue_amt | \~100K rows | Full refresh daily |
| **mart_risk_migration** | Gold Mart | Gold | customer_id, from_risk, to_risk, migration_date, direction | \~50K rows | Full refresh daily |

Section 08

## SCD Type 2 — Historical Tracking Design

The core mechanism that enables point-in-time queries and full customer history. Implemented via dbt Snapshots + Azure Synapse MERGE.

Figure 7 — SCD Type 2 five-step process and resulting table structure with example customer migration

#### 📐 dbt Snapshot Config

snapshots/customer_history_snapshot.sql

```
{% snapshot customer_history_snapshot %}
  {{ config(
    target_database='FINTECH_DB',
    target_schema='SILVER_SCHEMA',
    unique_key='customer_id',
    strategy='check',
    check_cols=['risk_band', 'credit_score',
                 'credit_limit', 'segment']
  ) }}

  SELECT * FROM {{ ref('stg_customers') }}
{% endsnapshot %}
-- dbt adds: dbt_scd_id, dbt_updated_at,
-- dbt_valid_from, dbt_valid_to, dbt_is_current
```

#### 🔄 Azure Synapse MERGE Logic

Silver Layer — MERGE operation (T-SQL)

```
MERGE dim_customer_history AS target
USING stg_customers_new AS source
  ON target.customer_id = source.customer_id
  AND target.is_current = 1
WHEN MATCHED AND (
  target.risk_band <> source.risk_band OR
  target.credit_score <> source.credit_score
) THEN UPDATE SET
  target.valid_to = GETDATE(),
  target.is_current = 0
WHEN NOT MATCHED THEN INSERT
  (customer_id, risk_band, credit_score,
   valid_from, valid_to, is_current)
  VALUES (source.customer_id, source.risk_band,
   source.credit_score, GETDATE(), '9999-12-31', 1);
```

Section 09

## dbt Model Lineage & Structure

Full dbt lineage showing how raw Bronze data flows through 4 transformation layers to produce the Gold marts.

Figure 8 — dbt Model Lineage: Bronze sources through 4 transformation layers to Gold marts

Section 11

## Azure Infrastructure Architecture

All Azure services used in the platform, their SKUs, roles, and connectivity.

Figure 9 — Azure Infrastructure: Resource group architecture with all services, roles, and connectivity

### 11.1 — Azure Services Reference Table

| Azure Service | Purpose | SKU / Tier | Config |
| --- | --- | --- | --- |
| **Azure Data Lake Storage Gen2** | Raw file storage for Bronze, Silver, Gold layers | Standard LRS | Hierarchical namespace enabled, 3 containers |
| **Azure Data Factory** | Ingestion orchestration for Copy Activity pipelines | Standard | Linked services: ADLS + Source CSV |
| **Azure Synapse Analytics** | Serverless SQL query engine for Silver & Gold layers | Serverless SQL Pool | SILVER_SCHEMA + GOLD_SCHEMA databases |
| **Azure Kubernetes Service (AKS)** | Hosting Apache Airflow scheduler + workers | Standard B2s nodes (3) | Helm chart: apache-airflow 2.x, KubernetesExecutor |
| **Azure Container Registry** | Docker images for dbt + Airflow custom operators | Basic | Version-tagged, integrated with AKS |
| **Azure Key Vault** | Secrets management (connection strings, passwords) | Standard | Synapse conn, ADLS key, dbt profiles |
| **Azure Monitor + Log Analytics** | Pipeline logging, alerting, dashboards | Pay-per-GB | Alert rules: pipeline failure → Email + Teams |
| **GitHub Actions** | CI/CD: dbt compile, test, and deploy automation | Free/Team | Triggers: PR → main branch |

Section 12

## Data Quality Framework

Multi-layer data quality validation built directly into the dbt models and enforced via Airflow pipeline gates.

#### 🧪 dbt Generic Tests

models/staging/\_schema.yml

```
version: 2
models:
  - name: stg_customers
    columns:
      - name: customer_id
        tests:
          - unique           # No duplicate customers
          - not_null         # No missing IDs
      - name: risk_band
        tests:
          - accepted_values:
              values: ['LOW', 'MEDIUM', 'HIGH']
      - name: credit_score
        tests:
          - not_null
          - dbt_utils.between:
              min_value: 300
              max_value: 850
```

#### ⏱️ Freshness Checks (dbt source)

models/sources.yml

```
sources:
  - name: bronze
    database: FINTECH_DB
    schema: BRONZE_SCHEMA
    loaded_at_field: ingestion_time
    freshness:
      warn_after:
        count: 12
        period: hour
      error_after:
        count: 24
        period: hour
    tables:
      - name: bronze_customers
      - name: bronze_loans
# Triggers Airflow alert if data > 24h stale
```

### 12.1 — Data Quality Rules Matrix

| Rule | Type | Applied To | Failure Action | Severity |
| --- | --- | --- | --- | --- |
| `unique(customer_id)` | Structural | All customer tables | Block pipeline, alert DE | Critical |
| `not_null(loan_id)` | Structural | fct_loans | Block pipeline, alert DE | Critical |
| `risk_band in [LOW,MEDIUM,HIGH]` | Domain | dim_customer_history | Warning, quarantine rows | Warning |
| `credit_score between 300-850` | Range | stg_customers | Warning, flag rows | Warning |
| `freshness < 24h` | Timeliness | All Bronze sources | Error + Email alert | Critical |
| `FK relationships(customer_sk)` | Referential | Fact tables → Dimensions | Block pipeline | Critical |
| `loan_amount > 0` | Business Rule | fct_loans | Reject row, log | High |
| `dpd >= 0` | Business Rule | fct_collections | Reject row, log | High |

Section 13-14

## Semantic Layer, Data Marts & Reporting

The Gold layer provides pre-aggregated, business-ready data marts consumed directly by Power BI.

### 13.1 — mart_customer360 (Primary Deliverable)

#### 📐 mart_customer360 Schema

| Column | Type | Description |
| --- | --- | --- |
| `customer_id` | VARCHAR | Natural key |
| `full_name` | VARCHAR | Current name |
| `current_risk_band` | VARCHAR | LOW / MEDIUM / HIGH |
| `current_credit_score` | INT | Latest score (300-850) |
| `current_credit_limit` | DECIMAL | Active credit limit |
| `active_loans_count` | INT | Open loans |
| `total_exposure` | DECIMAL | Sum of outstanding balances |
| `total_overdue_amount` | DECIMAL | Total overdue across loans |
| `limit_utilization_pct` | DECIMAL | exposure / credit_limit × 100 |
| `last_updated_at` | TIMESTAMP | Record freshness |

#### 📊 Power BI Dashboards

**Dashboard 1: Executive Summary**

Total Customers · Total Portfolio · Total Overdue · Collection Rate

**Dashboard 2: Customer 360**

Customer History · Risk History · Limit History · Loan History (single customer view)

**Dashboard 3: Collections Analytics**

Bucket Distribution · DPD Analysis · Recovery Performance · Overdue Trend

**Dashboard 4: Risk Analytics**

Risk Migration · Score Distribution · Default Analysis · Risk Band Trend

### 13.2 — Risk Migration Design

Figure 10 — Risk Migration State Machine: Tracks customer transitions between LOW/MEDIUM/HIGH risk bands

Section 15

## Source-to-Target Mapping

Complete data lineage from raw source fields to target mart columns.

| Source System | Source Table | Key Fields | Transformation | Target Table | Layer |
| --- | --- | --- | --- | --- | --- |
| Operational DB | `customers.csv` | customer_id, name, risk_band, credit_score, segment, city | Rename, cast, SCD2 snapshot | **dim_customer_history** | Silver |
| Operational DB | `loans.csv` | loan_id, customer_id, amount, disbursement_date, tenor, status, dpd | FK resolution, incremental load | **fct_loans** | Silver |
| Operational DB | `collections.csv` | collection_id, loan_id, amount, bucket, dpd, collection_date | Bucket categorization, DPD calc | **fct_collections** | Silver |
| Operational DB | `limits.csv` | customer_id, credit_limit, limit_type, effective_date | SCD2 snapshot for limit changes | **dim_limit_history** | Silver |
| Silver Layer | `dim_customer_history + fct_loans + dim_limit_history` | customer_id, risk_band, active_loans, exposure, overdue | Aggregation, mart join logic | **mart_customer360** | Gold |
| Silver Layer | `fct_loans` | loan_id, amount, balance, dpd, tenor, status | Performance metrics calculation | **mart_loan_performance** | Gold |
| Silver Layer | `fct_collections` | bucket, dpd, amount, recovery_amount | Recovery rate, bucket aggregation | **mart_collections** | Gold |
| Silver Layer | `dim_customer_history (SCD2)` | risk_band changes, is_current, valid_from, valid_to | Migration detection logic (prev vs current) | **mart_risk_migration** | Gold |

Section 16

## Project Roadmap

12-phase delivery plan aligned with the DEPI graduation timeline.

Figure 11 — Project Roadmap: 12-week Gantt chart showing phase dependencies and timeline

Section 17

## Risks & Mitigation Strategy

Identified risks with probability, impact, and mitigation plans.

| # | Risk | Probability | Impact | Category | Mitigation |
| --- | --- | --- | --- | --- | --- |
| **R-01** | Data quality issues in source CSV (nulls, wrong types, out-of-range values) | High | High | Data Quality | dbt not_null + accepted_values tests at Bronze ingestion; quarantine rows; alert on failure |
| **R-02** | Schema changes in source systems break downstream models | Medium | High | Technical | Metadata framework; contract tests via dbt; CI pipeline catches schema drift before deploy |
| **R-03** | Late or missing source data delivery (CSV not landing before pipeline) | Medium | Medium | Operational | Airflow FileSensor waits for file arrival; freshness check alerts if no data within 2h |
| **R-04** | SCD2 logic errors causing duplicate current records | Low | Critical | Data Model | dbt unique test on (customer_id + is_current=TRUE); automated test blocks deployment |
| **R-05** | Azure cost overrun (AKS cluster running 24/7) | Medium | Medium | Financial | AKS auto-scale down; Azure cost alerts at $200; use spot nodes for non-critical workers |
| **R-06** | Airflow pipeline timeout on large data volume runs | Low | Medium | Performance | Synapse Serverless auto-scales; set Airflow task timeout to 2h; incremental loads only |
| **R-07** | Power BI DirectQuery performance degradation on large Gold mart | Medium | Low | Performance | Add indexed views on Synapse; switch to Import mode for static dimensions |

Figure 12 — Risk Matrix: Probability vs. Impact for all 7 identified project risks

Section 18

## Technology Stack Summary

Complete technology inventory with justifications for each selection.

| Layer | Technology | Version | Role | Why Chosen |
| --- | --- | --- | --- | --- |
| Programming | **🐍 Python** | 3.11+ | Data generation, ingestion scripts, Airflow operators | Industry standard; rich ecosystem (pandas, faker, requests) |
| Data Generation | **Faker + Pandas** | Latest | Synthetic FinTech dataset creation | Realistic data with controlled distributions |
| Cloud Platform | **☁️ Microsoft Azure** | — | All infrastructure hosting | Enterprise-grade; native integration with Power BI; cost-effective for academic project |
| Raw Storage | **🏔️ Azure Data Lake Gen2** | — | Bronze + Silver + Gold file storage | Hierarchical namespace; native Synapse integration; scalable petabyte storage |
| Data Warehouse | **⚡ Azure Synapse Analytics** | — | Serverless SQL queries on ADLS; T-SQL MERGE for SCD2 | Pay-per-query (academic budget-friendly); no server management; native ADLS support |
| Transformation | **🔴 dbt Core** | 1.7+ | Staging → Snapshots → Intermediate → Marts | SQL-first approach; built-in testing; lineage docs; SCD2 snapshots out of the box |
| SCD Type 2 | **dbt Snapshots** | — | Customer history + Limit history | Native dbt feature; strategy=check on tracked columns; zero custom code needed |
| Incremental Load | **Synapse MERGE** | T-SQL | MATCHED/NOT MATCHED upsert logic | Native T-SQL; atomic operation; handles SCD2 open/close in one statement |
| Orchestration | **🌀 Apache Airflow** | 2.x | DAG-based pipeline scheduling and monitoring | Industry standard; rich operator library; web UI; Kubernetes-native execution |
| Query Language | **🗄️ SQL / T-SQL** | — | All transformations, dbt models, Silver/Gold layer queries | Universal; Synapse uses T-SQL dialect; well-suited for dimensional modeling |
| Data Quality | **dbt Tests + Freshness** | — | Structural + domain + timeliness validation | Declarative YAML config; CI/CD-integrated; blocks deployment on failure |
| Reporting | **📊 Power BI** | — | 4 operational and executive dashboards | Native Synapse connector; DirectQuery support; most common BI tool in FinTech |
| Source Control | **🐙 GitHub** | — | dbt project, Airflow DAGs, Python scripts, documentation | Standard; GitHub Actions CI/CD; free for academic use |
| Documentation | **GitHub Wiki + dbt docs** | — | Architecture docs, data dictionary, lineage graph | dbt generate docs creates interactive lineage; GitHub Wiki for runbooks |

Section 19

## Glossary

Key terms and definitions used throughout this document.

| Term | Definition |
| --- | --- |
| **C4 Model** | A hierarchical architecture diagramming approach by Simon Brown: Context, Container, Component, Code |
| **Medallion Architecture** | Lakehouse pattern with Bronze (raw), Silver (cleaned/historized), Gold (business-ready) layers |
| **SCD Type 2** | Slowly Changing Dimension Type 2 — tracks historical changes by adding new rows with effective dates |
| **Customer 360** | A complete, single view of a customer aggregating all data points (profile, risk, loans, collections) |
| **DPD** | Days Past Due — number of days a loan payment is overdue |
| **DAG** | Directed Acyclic Graph — Airflow's pipeline definition structure |
| **dbt** | data build tool — SQL-based transformation framework with testing and documentation |
| **ADLS Gen2** | Azure Data Lake Storage Generation 2 — hierarchical namespace file storage on Azure |

| Term | Definition |
| --- | --- |
| **AKS** | Azure Kubernetes Service — managed Kubernetes cluster for running containerized Airflow |
| **Synapse** | Azure Synapse Analytics — serverless SQL query engine integrated with ADLS |
| **Mart** | A specialized, pre-aggregated dataset optimized for a specific business domain |
| **PIT** | Point-In-Time — ability to query data as it was at any historical date |
| **Risk Migration** | Movement of a customer between risk bands (LOW/MEDIUM/HIGH) over time |
| **Credit Limit** | Maximum credit amount approved for a customer; tracked historically via SCD2 |
| **ELT** | Extract-Load-Transform — data is loaded raw first, then transformed in the warehouse |
| **Lineage** | End-to-end data flow documentation showing how data moves from source to consumption |

FinTech Customer 360 Lakehouse Platform

Architecture Design Document — C4 Model | DEPI AI & Data Engineering Program

Version 1.0 | November 2026

Confidential — Academic Use Only