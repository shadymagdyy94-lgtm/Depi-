"""
FinTech Customer 360 — synthetic source data generator (Data Generation phase).

Generates the operational "source system" tables described in the architecture document
(customers, accounts, cards, loans, installments, collections, limits, transactions, customer snapshots)
for 100,000 fictional customers, and writes them as CSV, Parquet, Excel and one SQLite database.

Everything is fake: names, phone numbers, national IDs, account numbers and card numbers are random.
Card numbers use the public TEST ranges (400000 / 510510) and only the masked form is exported.

Run:  .venv\\Scripts\\python data_generation\\generate_data.py            (all 100,000 customers)
      .venv\\Scripts\\python data_generation\\generate_data.py --customers 1000   (quick test)
"""
import argparse
import sqlite3
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SEED = 42
AS_OF = pd.Timestamp("2026-11-22")          # snapshot date of the "operational system"
START = pd.Timestamp("2021-01-01")          # first customer join date
EXCEL_MAX_ROWS = 1_000_000                  # Excel sheet limit is 1,048,576 rows

FIRST_M = ["Mohamed", "Ahmed", "Mahmoud", "Mostafa", "Omar", "Youssef", "Ali", "Hassan", "Hussein", "Ibrahim",
           "Khaled", "Tarek", "Amr", "Karim", "Sherif", "Hesham", "Walid", "Islam", "Ayman", "Sameh", "Hany",
           "Adel", "Ashraf", "Emad", "Ehab", "Fady", "Bassem", "Ramy", "Wael", "Yasser", "Ziad", "Marwan",
           "Seif", "Abdelrahman", "Abdallah", "Mina", "Peter", "Bishoy", "Kirollos", "Shady", "Nader", "Magdy"]
FIRST_F = ["Fatma", "Mariam", "Nour", "Sara", "Aya", "Salma", "Yasmin", "Heba", "Mona", "Dina", "Rania",
           "Reham", "Shaimaa", "Noha", "Eman", "Asmaa", "Hala", "Amira", "Nada", "Rana", "Farah", "Habiba",
           "Malak", "Jana", "Laila", "Hagar", "Doaa", "Ghada", "Marwa", "Nermeen", "Christine", "Marina"]
LAST = ["Mohamed", "Ahmed", "Hassan", "Ali", "Ibrahim", "Mahmoud", "Mostafa", "Abdelaziz", "Sayed", "Fathy",
        "Gamal", "Saad", "Salem", "Farouk", "Kamal", "Nabil", "Ragab", "Shehata", "Soliman", "Abdelhamid",
        "Elsayed", "Fouad", "Hamdy", "Helmy", "Lotfy", "Mansour", "Morsy", "Osman", "Ramadan", "Rashad",
        "Shawky", "Tawfik", "Youssef", "Zaki", "Girgis", "Hanna", "Boutros", "Wahba", "Nasr", "Badawy"]
CITIES = {"Cairo": 0.26, "Giza": 0.16, "Alexandria": 0.14, "Dakahlia": 0.06, "Sharqia": 0.06, "Qalyubia": 0.05,
          "Gharbia": 0.04, "Monufia": 0.03, "Beheira": 0.03, "Port Said": 0.02, "Ismailia": 0.02, "Suez": 0.02,
          "Damietta": 0.02, "Faiyum": 0.02, "Minya": 0.02, "Asyut": 0.02, "Sohag": 0.01, "Luxor": 0.01, "Aswan": 0.01}
CITY_CODE = {c: i + 1 for i, c in enumerate(CITIES)}
MOBILE_PREFIX = ["010", "011", "012", "015"]
SEGMENTS = {"Mass": 0.62, "Affluent": 0.25, "Premium": 0.10, "SME Owner": 0.03}
LOAN_PRODUCTS = {  # product: (share, min amount, max amount, tenors in months, yearly rate range)
    "Personal Loan": (0.45, 10_000, 400_000, [12, 24, 36, 48, 60], (0.18, 0.28)),
    "Auto Loan": (0.15, 150_000, 1_500_000, [36, 48, 60, 72], (0.16, 0.24)),
    "Consumer Durables": (0.20, 5_000, 120_000, [6, 9, 12, 18, 24], (0.20, 0.32)),
    "Mortgage": (0.05, 800_000, 6_000_000, [120, 180, 240], (0.12, 0.18)),
    "SME Loan": (0.07, 100_000, 3_000_000, [12, 24, 36, 60], (0.17, 0.26)),
    "BNPL": (0.08, 1_000, 30_000, [3, 6, 9, 12], (0.00, 0.30)),
}
# Borrower behaviour (Shady 2026-11-23): regular payers, late payers, paid-off, defaulted
BEHAVIOUR = {"Regular": 0.55, "Late": 0.20, "Paid Off": 0.18, "Defaulted": 0.07}


def choice(rng, d: dict, n: int):
    keys = list(d)
    p = np.array([d[k][0] if isinstance(d[k], tuple) else d[k] for k in keys], dtype=float)
    return rng.choice(keys, size=n, p=p / p.sum())


def rand_dates(rng, start: pd.Timestamp, end, n: int):
    """Uniform dates between start and end (end may be an array)."""
    end = pd.to_datetime(end)
    span = (np.asarray(end, dtype="datetime64[D]") - np.datetime64(start.date(), "D")).astype(int)
    span = np.maximum(span, 1)
    return pd.to_datetime(np.datetime64(start.date(), "D") + rng.integers(0, span + 1, n).astype("timedelta64[D]"))


def luhn_complete(prefix_digits: np.ndarray) -> np.ndarray:
    """prefix_digits: (n, 15) ints -> (n,) check digits so that the 16-digit number passes Luhn."""
    d = prefix_digits[:, ::-1].copy()
    d[:, ::2] *= 2
    d[d > 9] -= 9
    return (10 - d.sum(axis=1) % 10) % 10


def gen_customers(rng, n):
    gender = rng.choice(["M", "F"], n, p=[0.58, 0.42])
    first = np.where(gender == "M", rng.choice(FIRST_M, n), rng.choice(FIRST_F, n))
    father, family = rng.choice(FIRST_M, n), rng.choice(LAST, n)
    full_name = pd.Series(first) + " " + father + " " + family
    birth = rand_dates(rng, pd.Timestamp("1958-01-01"), pd.Timestamp("2004-12-31"), n)
    city = choice(rng, CITIES, n)
    join = rand_dates(rng, START, AS_OF - pd.Timedelta(days=30), n)
    phone = pd.Series(rng.choice(MOBILE_PREFIX, n)) + pd.Series(rng.integers(0, 10**8, n)).astype(str).str.zfill(8)
    while phone.duplicated().any():                                   # phone numbers must be unique
        dup = phone.duplicated()
        phone[dup] = (pd.Series(rng.choice(MOBILE_PREFIX, dup.sum())) +
                      pd.Series(rng.integers(0, 10**8, dup.sum())).astype(str).str.zfill(8)).to_numpy()
    # fake 14-digit national ID: century(2/3) + YYMMDD + governorate + 4 random + check
    century = np.where(birth.year >= 2000, "3", "2")
    nid = (pd.Series(century) + birth.strftime("%y%m%d") + pd.Series([f"{CITY_CODE[c]:02d}" for c in city])
           + pd.Series(rng.integers(0, 10**4, n)).astype(str).str.zfill(4) + pd.Series(rng.integers(0, 10, n)).astype(str))
    seg = choice(rng, SEGMENTS, n)
    income_base = pd.Series(seg).map({"Mass": 9_000, "Affluent": 30_000, "Premium": 90_000, "SME Owner": 60_000}).to_numpy()
    income = np.round(income_base * rng.lognormal(0, 0.45, n), -2)
    ids = np.arange(1, n + 1)
    cust = pd.DataFrame({
        "customer_id": [f"CUST{i:07d}" for i in ids],
        "full_name": full_name,
        "gender": gender,
        "birth_date": birth.date,
        "national_id": nid,
        "phone_number": phone,
        "email": (pd.Series(first).str.lower() + "." + pd.Series(family).str.lower()
                  + pd.Series(ids).astype(str) + "@example.com"),
        "city": city,
        "segment": seg,
        "monthly_income_egp": income,
        "employment_type": rng.choice(["Employee", "Self-employed", "Business Owner", "Retired", "Freelancer"], n,
                                      p=[0.55, 0.15, 0.08, 0.10, 0.12]),
        "join_date": join.date,
        "kyc_status": rng.choice(["Verified", "Verified", "Verified", "Pending"], n),
    })
    return cust


def gen_accounts(rng, cust):
    n = len(cust)
    per = rng.choice([1, 2, 3], n, p=[0.6, 0.3, 0.1])
    cid = np.repeat(cust["customer_id"].to_numpy(), per)
    join = np.repeat(pd.to_datetime(cust["join_date"]).to_numpy(), per)
    m = len(cid)
    acc_no = pd.Series(rng.integers(10**12, 10**13, m)).astype(str)
    acc = pd.DataFrame({
        "account_id": [f"ACC{i:08d}" for i in range(1, m + 1)],
        "customer_id": cid,
        "account_number": "EG" + pd.Series(rng.integers(10, 99, m)).astype(str) + "0099" + acc_no,  # fake IBAN-like
        "account_type": rng.choice(["Current", "Savings", "Payroll", "Wallet"], m, p=[0.35, 0.35, 0.2, 0.1]),
        "currency": rng.choice(["EGP", "EGP", "EGP", "EGP", "USD"], m),
        "open_date": pd.to_datetime(np.maximum(rand_dates(rng, START, AS_OF, m).to_numpy(), join)).date,
        "current_balance": np.round(rng.lognormal(9.5, 1.3, m), 2),
        "status": rng.choice(["Active", "Active", "Active", "Active", "Dormant", "Closed"], m),
    })
    return acc


def gen_cards(rng, cust, acc):
    has = rng.random(len(cust)) < 0.65
    owners = cust.loc[has, ["customer_id", "segment", "join_date"]].reset_index(drop=True)
    m = len(owners)
    first_acc = acc.drop_duplicates("customer_id").set_index("customer_id")["account_id"]
    network = rng.choice(["Visa", "Mastercard", "Meeza"], m, p=[0.5, 0.35, 0.15])
    bin6 = np.where(network == "Mastercard", "510510", "400000")         # public test BIN ranges
    body = rng.integers(0, 10, (m, 9))
    prefix = np.column_stack([np.array([list(map(int, b)) for b in bin6]), body])
    check = luhn_complete(prefix)
    last4 = [f"{a}{b}{c}{d}" for a, b, c, d in zip(prefix[:, 12], prefix[:, 13], prefix[:, 14], check)]
    issue = pd.to_datetime(np.maximum(rand_dates(rng, START, AS_OF, m).to_numpy(),
                                      pd.to_datetime(owners["join_date"]).to_numpy()))
    limit_base = owners["segment"].map({"Mass": 15_000, "Affluent": 60_000, "Premium": 200_000, "SME Owner": 120_000}).to_numpy()
    card = pd.DataFrame({
        "card_id": [f"CARD{i:07d}" for i in range(1, m + 1)],
        "customer_id": owners["customer_id"],
        "account_id": owners["customer_id"].map(first_acc).to_numpy(),
        "card_number_masked": [b[:4] + " " + b[4:6] + "** **** " + l for b, l in zip(bin6, last4)],
        "card_type": rng.choice(["Credit", "Debit", "Prepaid"], m, p=[0.45, 0.45, 0.10]),
        "network": network,
        "issue_date": issue.date,
        "expiry_date": (issue + pd.DateOffset(years=5)).date,
        "card_limit_egp": np.round(limit_base * rng.uniform(0.5, 1.5, m), -3),
        "status": rng.choice(["Active", "Active", "Active", "Blocked", "Expired"], m),
    })
    return card


def gen_loans(rng, cust):
    n = len(cust)
    per = rng.choice([0, 1, 2, 3], n, p=[0.15, 0.55, 0.22, 0.08])
    idx = np.repeat(np.arange(n), per)
    m = len(idx)
    product = choice(rng, LOAN_PRODUCTS, m)
    lo = np.array([LOAN_PRODUCTS[p][1] for p in product], float)
    hi = np.array([LOAN_PRODUCTS[p][2] for p in product], float)
    amount = np.round(np.exp(rng.uniform(np.log(lo), np.log(hi))), -2)
    tenor = np.array([rng.choice(LOAN_PRODUCTS[p][3]) for p in product])
    r_lo = np.array([LOAN_PRODUCTS[p][4][0] for p in product])
    r_hi = np.array([LOAN_PRODUCTS[p][4][1] for p in product])
    rate = np.round(rng.uniform(r_lo, r_hi), 4)
    join = pd.to_datetime(cust["join_date"]).to_numpy()[idx]
    behaviour = choice(rng, BEHAVIOUR, m)
    # Paid-off loans must have started long enough ago to be fully repaid (normally, or early)
    latest_start = np.where(behaviour == "Paid Off",
                            np.minimum(AS_OF - pd.to_timedelta(tenor * 30, "D"), AS_OF - pd.Timedelta(days=60)),
                            AS_OF - pd.Timedelta(days=45))
    latest_start = pd.to_datetime(np.maximum(pd.to_datetime(latest_start), join + np.timedelta64(1, "D")))
    disb = rand_dates(rng, START, latest_start, m)
    disb = pd.to_datetime(np.maximum(disb.to_numpy(), join))
    mrate = rate / 12
    with np.errstate(divide="ignore", invalid="ignore"):
        inst = np.where(mrate > 0, amount * mrate / (1 - (1 + mrate) ** (-tenor)), amount / tenor)
    inst = np.round(inst, 2)
    loans = pd.DataFrame({
        "loan_id": [f"LN{i:08d}" for i in range(1, m + 1)],
        "customer_id": cust["customer_id"].to_numpy()[idx],
        "product_type": product,
        "loan_amount_egp": amount,
        "interest_rate": rate,
        "tenor_months": tenor,
        "disbursement_date": disb.date,
        "maturity_date": (disb + pd.to_timedelta(tenor * 30.4375, "D")).date,
        "monthly_installment": inst,
        "repayment_behaviour": behaviour,
    })
    return loans


def gen_installments(rng, loans):
    """One row per installment due up to AS_OF (paid-off loans: all of them)."""
    disb = pd.to_datetime(loans["disbursement_date"]).to_numpy()
    tenor = loans["tenor_months"].to_numpy()
    months_elapsed = ((AS_OF.to_datetime64() - disb) / np.timedelta64(1, "D") / 30.4375).astype(int)
    beh = loans["repayment_behaviour"].to_numpy()
    # only installments already due by AS_OF exist (audit 2026-11-29: paid-off loans used to get installments due AFTER
    # the extract date, which came out "Overdue" and put overdue amounts on closed loans)
    n_due = np.clip(months_elapsed, 0, tenor)
    # some paid-off loans were settled early: fewer, bigger installments are not modelled; mark early settlement instead
    li = np.repeat(np.arange(len(loans)), n_due)
    k = np.concatenate([np.arange(1, c + 1) for c in n_due]) if len(li) else np.array([], int)
    due = pd.to_datetime(disb[li]) + pd.to_timedelta(k * 30.4375, "D")
    amt = loans["monthly_installment"].to_numpy()[li]
    b = beh[li]
    m = len(li)
    # days late per installment, by behaviour
    late = np.zeros(m)
    r = rng.random(m)
    late = np.where(b == "Regular", np.where(r < 0.06, rng.integers(1, 10, m), 0), late)
    late = np.where(b == "Paid Off", np.where(r < 0.04, rng.integers(1, 8, m), 0), late)
    late = np.where(b == "Late", np.where(r < 0.55, rng.integers(5, 75, m), 0), late)
    # defaulted: pays normally until a default point, then stops paying
    total = n_due[li]
    stop_at = (total * rng.uniform(0.2, 0.7, m)).astype(int)          # 0 = never paid
    defaulted_unpaid = (b == "Defaulted") & (k > stop_at)
    late = np.where((b == "Defaulted") & ~defaulted_unpaid, np.where(r < 0.35, rng.integers(5, 45, m), 0), late)
    paid_date = due + pd.to_timedelta(late, "D")
    unpaid = defaulted_unpaid | (paid_date > AS_OF)
    # a paid-off loan paid every installment by AS_OF (a late one is paid by AS_OF at the latest)
    paid_off = b == "Paid Off"
    paid_date = pd.to_datetime(np.where(paid_off & (paid_date > AS_OF), AS_OF.to_datetime64(), paid_date.to_numpy()))
    late = np.where(paid_off, np.maximum((paid_date - due) / pd.Timedelta(days=1), 0), late)
    unpaid &= ~paid_off
    # late payers: their newest 1-2 installments are still open
    # late payers: their newest 1-2 installments (due in the last ~75 days) are still open
    last_k = (k >= total - rng.integers(0, 2, m)) & (due >= AS_OF - pd.Timedelta(days=75))
    unpaid |= (b == "Late") & last_k & (r < 0.5)
    paid_amt = np.where(unpaid, 0.0, amt)
    partial = (b == "Defaulted") & defaulted_unpaid & (rng.random(m) < 0.15)
    paid_amt = np.where(partial, np.round(amt * rng.uniform(0.1, 0.6, m), 2), paid_amt)
    dpd = np.where(unpaid, (AS_OF.to_datetime64() - due.to_numpy()) / np.timedelta64(1, "D"), late).astype(int)
    status = np.where(paid_amt >= amt, np.where(late > 0, "Paid Late", "Paid On Time"),
                      np.where(paid_amt > 0, "Partially Paid", "Overdue"))
    inst = pd.DataFrame({
        "installment_id": [f"INS{i:09d}" for i in range(1, m + 1)],
        "loan_id": loans["loan_id"].to_numpy()[li],
        "installment_no": k,
        "due_date": due.date,
        "amount_due": amt,
        "paid_date": pd.Series(paid_date.date).where(~unpaid | partial, None),
        "amount_paid": paid_amt,
        "days_past_due": np.maximum(dpd, 0),
        "status": status,
    })
    return inst


def finish_loans(loans, inst):
    g = inst.groupby("loan_id")
    paid = g["amount_paid"].sum()
    open_inst = inst[inst["status"].isin(["Overdue", "Partially Paid"])]
    overdue_amt = (open_inst["amount_due"] - open_inst["amount_paid"]).groupby(open_inst["loan_id"]).sum()
    max_dpd = open_inst.groupby("loan_id")["days_past_due"].max()
    loans["total_paid"] = loans["loan_id"].map(paid).fillna(0).round(2)
    loans["overdue_amount"] = loans["loan_id"].map(overdue_amt).fillna(0).round(2)
    # outstanding_balance = remaining PRINCIPAL of the annuity after the installments paid so far (audit 2026-11-29:
    # it was "all remaining installments incl. future interest", up to 3.7x the loan amount)
    p, a = loans["loan_amount_egp"].to_numpy(float), loans["monthly_installment"].to_numpy(float)
    r = loans["interest_rate"].to_numpy(float) / 12
    k = np.minimum(loans["total_paid"].to_numpy(float) / a, loans["tenor_months"].to_numpy(float))  # installments paid
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        bal = np.where(r > 0, p * (1 + r) ** k - a * ((1 + r) ** k - 1) / r, p - a * k)
    loans["outstanding_balance"] = np.clip(bal, 0, p).round(2)
    loans["dpd"] = loans["loan_id"].map(max_dpd).fillna(0).astype(int)
    # closed = paid off, or matured with no open installment left (an open installment keeps the loan open)
    has_open = loans["loan_id"].isin(open_inst["loan_id"])
    matured_clean = (pd.to_datetime(loans["maturity_date"]) <= AS_OF) & ~has_open
    closed = ((loans["repayment_behaviour"] == "Paid Off") & ~has_open) | matured_clean
    loans.loc[closed, ["outstanding_balance", "overdue_amount"]] = 0.0
    loans.loc[closed, "dpd"] = 0
    loans["loan_status"] = np.select(
        [closed, loans["dpd"] >= 180, loans["dpd"] >= 90, loans["dpd"] > 0],
        ["Closed - Paid Off", "Written Off", "Default (NPL)", "Active - Overdue"], "Active - Current")
    loans["dpd_bucket"] = pd.cut(loans["dpd"], [-1, 0, 30, 60, 90, 180, 10**6],
                                 labels=["Current", "1-30", "31-60", "61-90", "91-180", "180+"]).astype(str)
    loans["closed_date"] = np.where(closed, loans["maturity_date"], None)
    return loans


def gen_collections(rng, loans):
    over = loans[loans["dpd"] > 0].copy()
    m = len(over)
    reps = rng.integers(1, 4, m)
    o = over.loc[over.index.repeat(reps)].reset_index(drop=True)
    n = len(o)
    days_back = (rng.random(n) * np.minimum(o["dpd"].to_numpy(), 365)).astype(int)
    cdate = (AS_OF - pd.to_timedelta(days_back, "D"))
    dpd_at = np.maximum(o["dpd"].to_numpy() - days_back, 1)
    recover_p = np.select([dpd_at <= 30, dpd_at <= 90, dpd_at <= 180], [0.65, 0.35, 0.15], 0.05)
    recovered = np.where(rng.random(n) < recover_p, np.round(o["overdue_amount"].to_numpy() * rng.uniform(0.2, 1.0, n), 2), 0.0)
    col = pd.DataFrame({
        "collection_id": [f"COL{i:08d}" for i in range(1, n + 1)],
        "loan_id": o["loan_id"],
        "customer_id": o["customer_id"],
        "collection_date": cdate.date,
        "dpd_at_action": dpd_at,
        "bucket": pd.cut(dpd_at, [0, 30, 60, 90, 180, 10**6], labels=["1-30", "31-60", "61-90", "91-180", "180+"]).astype(str),
        "action": np.select([dpd_at <= 30, dpd_at <= 90, dpd_at <= 180],
                            [rng.choice(["SMS Reminder", "Call"], n), rng.choice(["Call", "Field Visit"], n),
                             rng.choice(["Field Visit", "Restructuring Offer"], n)], "Legal Notice"),
        "amount_due": o["overdue_amount"].round(2),
        "recovered_amount": recovered,
        "agent_id": [f"AGT{x:03d}" for x in rng.integers(1, 120, n)],
    })
    return col


def gen_limits(rng, cust, loans):
    """Credit limit history (SCD2 source), linked to lending (2026-11-30).

    Review events as before: first limit at join date (segment base) + 0-4 later reviews (policy factor).
    Loan approval events: a loan is only granted inside the approved line, so on every disbursement date the limit is
    raised to cover all loans open on that date (loan amounts x a per-customer headroom of 1.1-1.5, rounded up to
    1,000 EGP); a review can lower the limit but never below the loans open on its date. Hence open-book exposure
    (remaining principal <= loan amount) never exceeds the current limit. Customers with loans hold an "Installment"
    line; customers without loans keep the old split (Revolving / Installment).
    The main rng draws are exactly those of the previous version (same order and sizes), so every other table stays
    identical for seed 42; the extra draw (headroom) uses its own stream.
    """
    n = len(cust)
    changes = rng.choice([0, 1, 2, 3, 4], n, p=[0.35, 0.3, 0.2, 0.1, 0.05])
    rows = changes + 1
    idx = np.repeat(np.arange(n), rows)
    seq = np.concatenate([np.arange(r) for r in rows])
    join = pd.to_datetime(cust["join_date"]).to_numpy()[idx]
    base = cust["segment"].map({"Mass": 20_000, "Affluent": 80_000, "Premium": 250_000, "SME Owner": 150_000}).to_numpy()[idx]
    eff = np.where(seq == 0, join, rand_dates(rng, START, AS_OF, len(idx)).to_numpy())
    eff = np.maximum(eff, join)
    rev = pd.DataFrame({"customer_id": cust["customer_id"].to_numpy()[idx], "seq": seq, "effective_date": eff,
                        "factor": rng.choice([0.5, 0.75, 1.0, 1.25, 1.5, 2.0], len(idx)), "base": base})
    rev = rev.sort_values(["customer_id", "effective_date", "seq"]).reset_index(drop=True)
    rev["policy_limit"] = np.round(rev["base"] * rev.groupby("customer_id")["factor"].cumprod().clip(0.25, 4), -3)
    rev["kind"] = np.where(rev["seq"] == 0, "initial", "review")

    ln = loans[["customer_id", "disbursement_date", "closed_date", "loan_amount_egp"]].copy()
    ln["disb"] = pd.to_datetime(ln["disbursement_date"])
    ln["closed"] = pd.to_datetime(ln["closed_date"])
    app = pd.DataFrame({"customer_id": ln["customer_id"], "effective_date": ln["disb"].to_numpy(), "kind": "loan"})

    ev = pd.concat([rev[["customer_id", "effective_date", "kind", "policy_limit"]], app], ignore_index=True)
    ev["effective_date"] = pd.to_datetime(ev["effective_date"])
    ev["k"] = ev["kind"].map({"initial": 0, "review": 1, "loan": 2})
    ev = ev.sort_values(["customer_id", "effective_date", "k"]).reset_index(drop=True)
    ev["policy_limit"] = ev.groupby("customer_id")["policy_limit"].ffill()
    ev["ev_id"] = np.arange(len(ev))

    # loans open on each event date: disbursed on/before it and not closed before it
    pair = ev[["ev_id", "customer_id", "effective_date"]].merge(ln[["customer_id", "disb", "closed", "loan_amount_egp"]],
                                                               on="customer_id")
    pair = pair[(pair["disb"] <= pair["effective_date"]) & (pair["closed"].isna() | (pair["closed"] > pair["effective_date"]))]
    open_amt = pair.groupby("ev_id")["loan_amount_egp"].sum()
    rng2 = np.random.default_rng([SEED, 330])
    headroom = pd.Series(rng2.uniform(1.1, 1.5, n), index=cust["customer_id"].to_numpy())
    need = ev["ev_id"].map(open_amt).fillna(0).to_numpy() * ev["customer_id"].map(headroom).to_numpy()
    ev["credit_limit_egp"] = np.maximum(ev["policy_limit"].to_numpy(), np.ceil(need / 1000) * 1000)

    # one event per customer + day (the last one of the day holds: covers every loan granted that day)
    ev = ev.groupby(["customer_id", "effective_date"], as_index=False).agg(
        credit_limit_egp=("credit_limit_egp", "last"), k=("k", "min"))
    prev = ev.groupby("customer_id")["credit_limit_egp"].shift()
    ev = ev[~((ev["k"] == 2) & (ev["credit_limit_egp"] == prev))].reset_index(drop=True)   # loan inside the line: no event
    prev = ev.groupby("customer_id")["credit_limit_egp"].shift()
    ev["change_reason"] = np.select(
        [prev.isna(), (ev["k"] == 2) & (ev["credit_limit_egp"] > prev), ev["credit_limit_egp"] > prev,
         ev["credit_limit_egp"] < prev],
        ["Initial Limit", "Increase - New Loan", "Increase - Good History", "Decrease - Risk Review"], "Annual Review")
    has_loan = ev["customer_id"].isin(ln["customer_id"])
    ev["limit_type"] = np.where(has_loan, "Installment",
                                np.where(ev["customer_id"].str[-1].astype(int) % 3 == 0, "Revolving", "Installment"))
    ev["limit_id"] = [f"LIM{i:08d}" for i in range(1, len(ev) + 1)]
    ev["effective_date"] = ev["effective_date"].dt.date
    return ev[["limit_id", "customer_id", "credit_limit_egp", "limit_type", "change_reason", "effective_date"]]


def risk_from(dpd, paid_off_share, rng):
    score = 720 - dpd.clip(0, 360) * 0.9 + paid_off_share * 60 + rng.normal(0, 35, len(dpd))
    score = np.clip(np.round(score), 300, 850).astype(int)
    band = np.select([score >= 680, score >= 580], ["LOW", "MEDIUM"], "HIGH")
    return score, band


def add_customer_risk(rng, cust, loans):
    g = loans.groupby("customer_id")
    max_dpd = cust["customer_id"].map(g["dpd"].max()).fillna(0).to_numpy()
    paid_share = cust["customer_id"].map(g["repayment_behaviour"].apply(lambda s: (s == "Paid Off").mean())).fillna(0).to_numpy()
    score, band = risk_from(max_dpd, paid_share, rng)
    cust["credit_score"] = score
    cust["risk_band"] = band
    # current state of the customer (from loan statuses today): defaulted > late > regular > all paid off
    cat = cust["customer_id"].map(g["loan_status"].agg(
        lambda s: "Defaulted" if s.isin(["Written Off", "Default (NPL)"]).any()
        else "Late" if (s == "Active - Overdue").any()
        else "Regular" if (s == "Active - Current").any() else "Paid Off")).fillna("No Loans")
    cust["borrower_category"] = cat
    return cust


def gen_snapshots(rng, cust):
    """Score history of EVERY customer (SCD2 back-fill + point-in-time joins, audit 2026-11-29): one snapshot on the join
    date, then quarterly (2021-2025) and monthly (2026) up to AS_OF. The score drifts towards today's score (the last
    snapshot equals the current state), so risk-band migrations in both directions appear."""
    grid = np.array(list(pd.date_range(START, "2025-12-31", freq="QS")) + list(pd.date_range("2026-01-01", AS_OF, freq="MS")),
                    dtype="datetime64[ns]")
    ids = cust["customer_id"].to_numpy()
    joins = pd.to_datetime(cust["join_date"]).to_numpy()
    target = cust["credit_score"].to_numpy(int)
    out_id, out_date, out_score = [], [], []
    for i in range(len(cust)):
        dates = np.concatenate([[joins[i]], grid[grid > joins[i]]])
        n = len(dates)
        s = np.empty(n)
        s[0] = np.clip(target[i] + rng.normal(0, 70), 300, 850)
        noise = rng.normal(0, 18, n)
        for t in range(1, n):
            s[t] = s[t - 1] + 0.2 * (target[i] - s[t - 1]) + noise[t]
        s[-1] = target[i]
        out_id.append(np.repeat(ids[i], n)); out_date.append(dates); out_score.append(np.clip(np.round(s), 300, 850))
    snap = pd.DataFrame({"customer_id": np.concatenate(out_id),
                         "snapshot_date": pd.to_datetime(np.concatenate(out_date)).date,
                         "credit_score": np.concatenate(out_score).astype(int)})
    snap["risk_band"] = np.select([snap["credit_score"] >= 680, snap["credit_score"] >= 580], ["LOW", "MEDIUM"], "HIGH")
    seg = cust.set_index("customer_id")["segment"]
    snap["segment"] = snap["customer_id"].map(seg)
    return snap


def gen_transactions(rng, acc, n_txn):
    active = acc[acc["status"] != "Closed"].reset_index(drop=True)
    pick = rng.integers(0, len(active), n_txn)
    a = active.iloc[pick].reset_index(drop=True)
    opened = pd.to_datetime(a["open_date"])
    when = rand_dates(rng, START, AS_OF, n_txn)
    when = pd.to_datetime(np.maximum(when.to_numpy(), opened.to_numpy()))
    when = when + pd.to_timedelta(rng.integers(0, 86400, n_txn), "s")
    ttype = rng.choice(["POS Purchase", "Online Purchase", "ATM Withdrawal", "Transfer Out", "Transfer In",
                        "Salary Credit", "Bill Payment", "Loan Installment"], n_txn,
                       p=[0.26, 0.14, 0.14, 0.12, 0.10, 0.06, 0.12, 0.06])
    amount = np.round(rng.lognormal(6.3, 1.2, n_txn), 2)
    credit = np.isin(ttype, ["Transfer In", "Salary Credit"])
    tx = pd.DataFrame({
        "transaction_id": [f"TXN{i:09d}" for i in range(1, n_txn + 1)],
        "account_id": a["account_id"],
        "customer_id": a["customer_id"],
        "transaction_ts": when,
        "transaction_type": ttype,
        "direction": np.where(credit, "Credit", "Debit"),
        "amount_egp": amount,
        "channel": rng.choice(["Mobile App", "Internet Banking", "Branch", "ATM", "POS", "Wallet"], n_txn),
        "merchant_category": np.where(np.isin(ttype, ["POS Purchase", "Online Purchase"]),
                                      rng.choice(["Groceries", "Fuel", "Electronics", "Fashion", "Restaurants",
                                                  "Pharmacy", "Travel", "Education", "Utilities"], n_txn), None),
        "status": rng.choice(["Completed", "Completed", "Completed", "Completed", "Completed", "Failed", "Reversed"], n_txn),
    })
    return tx.sort_values("transaction_ts").reset_index(drop=True)


def write_excel(df: pd.DataFrame, path: Path, name: str):
    """Row-by-row streaming writer (xlsxwriter constant_memory) — low RAM even for millions of rows.
    Tables over EXCEL_MAX_ROWS are split into several sheets."""
    import xlsxwriter
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            fmt = "%Y-%m-%d" if (out[col].dropna().dt.normalize() == out[col].dropna()).all() else "%Y-%m-%d %H:%M:%S"
            out[col] = out[col].dt.strftime(fmt)
        elif out[col].dtype == object:
            first = out[col].dropna().head(1)
            if len(first) and isinstance(first.iloc[0], date):
                out[col] = out[col].map(lambda v: v.isoformat() if isinstance(v, date) else v)
    out = out.astype(object).where(out.notna(), None)
    wb = xlsxwriter.Workbook(str(path), {"constant_memory": True, "strings_to_numbers": False})
    bold = wb.add_format({"bold": True})
    parts = max(1, -(-len(out) // EXCEL_MAX_ROWS))
    for p in range(parts):
        ws = wb.add_worksheet(name[:25] if parts == 1 else f"{name[:22]}_{p + 1}")
        ws.write_row(0, 0, list(out.columns), bold)
        for r, row in enumerate(out.iloc[p * EXCEL_MAX_ROWS:(p + 1) * EXCEL_MAX_ROWS].itertuples(index=False, name=None), 1):
            ws.write_row(r, 0, row)
    wb.close()


def write_all(tables: dict, small_excel_only: bool, formats=("csv", "parquet", "excel", "db")):
    for sub in formats:
        (DATA / sub).mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(DATA / "csv" / f"{name}.csv", index=False, encoding="utf-8")
        if "parquet" in formats:
            df.to_parquet(DATA / "parquet" / f"{name}.parquet", index=False)
        print(f"  {name}: {len(df):,} rows")
    if "excel" not in formats and "db" not in formats:
        return
    # Excel: one workbook per table (Excel's sheet limit is ~1M rows -> big tables split into parts)
    for name, df in tables.items() if "excel" in formats else ():
        write_excel(df, DATA / "excel" / f"{name}.xlsx", name)
    if "db" not in formats:
        return
    # SQLite database with keys + indexes, ready to query or to export to the warehouse
    db = DATA / "db" / "fintech_source.db"
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.executescript((ROOT / "data" / "sql" / "sqlite_schema.sql").read_text(encoding="utf-8"))
    for name, df in tables.items():
        out = df.copy()
        for col in out.columns:
            if pd.api.types.is_datetime64_any_dtype(out[col]):
                out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M:%S")
        out.to_sql(name, con, if_exists="append", index=False, chunksize=50_000)
    con.executescript((ROOT / "data" / "sql" / "sqlite_indexes.sql").read_text(encoding="utf-8"))
    con.commit()
    con.close()


def write_only(tables: dict):
    """Rewrite selected tables in every format, leaving the other tables' files untouched."""
    db = DATA / "db" / "fintech_source.db"
    for name, df in tables.items():
        df.to_csv(DATA / "csv" / f"{name}.csv", index=False, encoding="utf-8")
        df.to_parquet(DATA / "parquet" / f"{name}.parquet", index=False)
        write_excel(df, DATA / "excel" / f"{name}.xlsx", name)
        if db.exists():
            con = sqlite3.connect(db)
            con.execute(f"delete from {name}")
            df.to_sql(name, con, if_exists="append", index=False, chunksize=50_000)
            con.commit()
            con.close()
        print(f"  {name}: {len(df):,} rows (csv, parquet, excel{', sqlite' if db.exists() else ''})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=100_000)
    ap.add_argument("--transactions", type=int, default=0, help="default = 10 per customer")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: data/); use it for test runs")
    ap.add_argument("--formats", nargs="*", default=["csv", "parquet", "excel", "db"],
                    choices=["csv", "parquet", "excel", "db"],
                    help="what to write (csv is always written: Bronze reads it); a new PC needs only csv parquet")
    ap.add_argument("--only", nargs="*", default=None,
                    help="write only these tables (all are still generated, so they match a full run); the SQLite table is replaced")
    args = ap.parse_args()
    global DATA
    if args.out:
        DATA = args.out
    rng = np.random.default_rng(SEED)
    t0 = time.time()
    n = args.customers
    print(f"Generating {n:,} customers (seed {SEED}, as-of {AS_OF.date()})")
    cust = gen_customers(rng, n)
    acc = gen_accounts(rng, cust)
    cards = gen_cards(rng, cust, acc)
    loans = gen_loans(rng, cust)
    inst = gen_installments(rng, loans)
    loans = finish_loans(loans, inst)
    cust = add_customer_risk(rng, cust, loans)
    coll = gen_collections(rng, loans)
    limits = gen_limits(rng, cust, loans)
    snaps = gen_snapshots(rng, cust)
    txns = gen_transactions(rng, acc, args.transactions or n * 10)
    tables = {"customers": cust, "accounts": acc, "cards": cards, "loans": loans, "installments": inst,
              "collections": coll, "limits": limits, "customer_snapshots": snaps, "transactions": txns}
    print("Writing CSV / Parquet / Excel / SQLite ...")
    if args.only:
        write_only({k: tables[k] for k in args.only})
    else:
        write_all(tables, small_excel_only=False, formats=tuple(set(args.formats) | {"csv"}))
    print(f"Done in {time.time() - t0:,.0f}s")


if __name__ == "__main__":
    main()
