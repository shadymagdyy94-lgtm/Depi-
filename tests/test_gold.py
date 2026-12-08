"""
Gold marts (phase 7) on the real warehouse: built, the right grain, the business definitions of the architecture
document v1.2 §13.1 hold, and the totals add back to Silver independently of the dbt tests.

  .venv\\Scripts\\python -m pytest tests\\test_gold.py -q      (after: dbt build --select marts)
"""
from pathlib import Path

import duckdb
import pytest

DB = Path(__file__).resolve().parents[1] / "warehouse" / "fintech.duckdb"
MARTS = ["mart_customer360", "mart_loan_performance", "mart_collections", "mart_risk_migration"]


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def one(con, sql):
    return con.sql(sql).fetchall()[0]


@pytest.mark.parametrize("mart", MARTS)
def test_mart_built_and_not_empty(con, mart):
    assert one(con, f"select count(*) from gold.{mart}")[0] > 0


def test_customer360_one_row_per_current_customer(con):
    rows, distinct = one(con, "select count(*), count(distinct customer_id) from gold.mart_customer360")
    current = one(con, "select count(*) from silver.dim_customer_history where is_current = 1")[0]
    assert rows == distinct == current


def test_customer360_has_no_contact_pii(con):
    cols = {r[0] for r in con.sql("select column_name from information_schema.columns "
                                  "where table_schema = 'gold' and table_name = 'mart_customer360'").fetchall()}
    assert not cols & {"phone_number", "email", "national_id", "phone_hash", "email_hash"}


def test_exposure_is_open_book_only(con):
    gold = one(con, "select sum(total_exposure) from gold.mart_customer360")[0]
    open_book = one(con, "select sum(outstanding_balance) from silver.fct_loans "
                         "where loan_status in ('Active - Current', 'Active - Overdue', 'Default (NPL)')")[0]
    assert abs(gold - open_book) < 0.01


def test_npl_ratio_matches_silver_definition(con):
    # v1.2 §13.1 definition: NPL balance (open, 90+ DPD or Default) / open balance. The value follows the source data
    # (1.5% on the generated data, ~25% on the Snowflake source since 2026-12-08), so Gold is checked against Silver.
    npl = one(con, "select sum(npl_balance) / sum(open_balance) from gold.mart_loan_performance")[0]
    ref = one(con, """select sum(case when is_open = 1 and (dpd >= 90 or loan_status = 'Default (NPL)') then outstanding_balance end)
                             / sum(case when is_open = 1 then outstanding_balance end) from silver.fct_loans""")[0]
    assert 0 < npl < 1 and abs(float(npl) - float(ref)) < 1e-6


def test_recovery_rate_is_ratio_of_sums(con):
    gold = one(con, "select sum(recovered_amount) / sum(amount_due) from gold.mart_collections")[0]
    silver = one(con, "select sum(recovered_amount) / sum(amount_due) from silver.fct_collections")[0]
    assert abs(gold - silver) < 1e-9


def test_risk_migration_direction_and_steps(con):
    bad = one(con, """
        select count(*) from gold.mart_risk_migration
        where from_risk = to_risk
           or (direction = 'Worsened') <> ((case to_risk when 'LOW' then 1 when 'MEDIUM' then 2 else 3 end)
                                         > (case from_risk when 'LOW' then 1 when 'MEDIUM' then 2 else 3 end))
           or is_direct_jump <> (case when steps = 2 then 1 else 0 end)""")[0]
    assert bad == 0
