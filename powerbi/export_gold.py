"""
Phase 9 — the data of the Power BI semantic model (Import mode) on this PC: one Parquet file per model table, read by
the Power Query of powerbi/FinTech360.SemanticModel (parameter DataFolder). On Azure the same tables come from the
Synapse pool instead; the model, measures and report stay the same.

  .venv\\Scripts\\python powerbi\\export_gold.py          (after dbt built Gold; then Refresh in Power BI Desktop)

Gold marts + the Silver tables that the Customer 360 page needs (history of one customer). PII: no phone / e-mail /
national id (they are hashed in Silver and never exported); full_name only in Customer, RLS by segment.
"""
import sys
import time
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "warehouse" / "fintech.duckdb"
OUT = ROOT / "powerbi" / "data"

# model table -> SELECT (column names are the model's column names)
TABLES = {
    "Date": "select date_sk::bigint as date_sk, full_date, year, quarter, month, month_name, iso_week, day_of_week, day_name, is_month_end "
            "from silver.dim_date",
    "Segment": "select distinct segment from silver.dim_customer_history",
    "Customer": "select customer_id, full_name, segment, city, current_risk_band, current_credit_score, "
                "current_version_since, current_credit_limit, total_loans_count, open_loans_count::bigint as open_loans_count, total_exposure, "
                "total_overdue_amount, max_dpd_open, limit_utilization_pct, has_defaulted_loan, lifetime_disbursed, "
                "risk_changes_count, last_risk_change_date, "
                # score distribution (doc §14): 50-point bands, e.g. '650-699'
                "cast(floor(current_credit_score / 50) * 50 as int)::varchar || '-' || "
                "cast(floor(current_credit_score / 50) * 50 + 49 as int)::varchar as score_band "
                "from gold.mart_customer360",
    # Customer 360 point-in-time (doc §14 "PIT slicer"): a date list with no relationship; the as-of measures read the
    # SCD2 version valid on the chosen date
    "As Of Date": "select full_date as as_of_date from silver.dim_date "
                  "where full_date between date '2021-01-01' and (select max(extract_date) from silver.fct_installments)",
    "Customer History": "select customer_sk, customer_id, risk_band, credit_score, segment, city, valid_from, valid_to, "
                        "is_current, version_no from silver.dim_customer_history",
    "Limit History": "select limit_sk, customer_id, limit_type, credit_limit_egp, change_reason, valid_from, valid_to, "
                     "is_current from silver.dim_limit_history",
    "Loans": "select loan_id, customer_id, disbursement_date_sk, product_type, loan_amount_egp, interest_rate, tenor_months, "
             "monthly_installment, total_paid, overdue_amount, outstanding_balance, dpd, loan_status, dpd_bucket, "
             "is_default, is_open from silver.fct_loans",
    "Installments": "select installment_id, loan_id, customer_id, installment_no, due_date_sk, due_date, paid_date, "
                    "amount_due, amount_paid, days_past_due, status from silver.fct_installments",
    "Loan Performance": "select cohort_month_sk::bigint as cohort_month_sk, product_type, segment, loans_disbursed, disbursed_amount, avg_tenor_months, "
                        "avg_interest_rate, open_loans::bigint as open_loans, paid_off_loans::bigint as paid_off_loans, "
                        "written_off_loans::bigint as written_off_loans, defaulted_loans::bigint as defaulted_loans, open_balance, "
                        "overdue_amount, npl_balance, avg_dpd_open, max_dpd, installments_due::bigint as installments_due, "
                        "installments_on_time::bigint as installments_on_time, installments_late::bigint as installments_late, "
                        "installment_amount_due, installment_amount_paid from gold.mart_loan_performance",
    "Collections": "select week_start_sk, week_start, bucket, bucket_order, action, segment, actions_count, loans_count, "
                   "customers_count, amount_due, recovered_amount, avg_dpd_at_action from gold.mart_collections",
    "Portfolio Snapshot": "select snapshot_date_sk::bigint as snapshot_date_sk, snapshot_date, segment, product_type, bucket, "
                          "bucket_order, installments_in_arrears, loans_in_arrears, arrears_amount "
                          "from gold.mart_portfolio_snapshot",
    "Risk Band Trend": "select snapshot_date_sk::bigint as snapshot_date_sk, snapshot_date, risk_band, segment, customers, "
                       "avg_credit_score from gold.mart_risk_band_trend",
    "Risk Migration":"select migration_id, customer_id, from_risk, to_risk, transition, from_credit_score, to_credit_score, "
                      "segment, migration_date, migration_date_sk, direction, steps, is_direct_jump "
                      "from gold.mart_risk_migration",
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    for name, sql in TABLES.items():
        t0 = time.time()
        dest = OUT / f"{name}.parquet"
        tmp = dest.with_suffix(".parquet.tmp")
        con.execute(f"COPY ({sql}) TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION snappy)")
        rows = con.execute(f"select count(*) from read_parquet('{tmp.as_posix()}')").fetchone()[0]
        expected = con.execute(f"select count(*) from ({sql})").fetchone()[0]
        if rows != expected:
            tmp.unlink()
            sys.exit(f"{name}: wrote {rows} rows, expected {expected}")
        tmp.replace(dest)                    # publish only a complete file (Power BI never reads a half-written one)
        print(f"  {name:18s} {rows:>10,} rows  {dest.stat().st_size / 1e6:6.1f} MB  ({time.time() - t0:.1f}s)")
    con.close()
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
