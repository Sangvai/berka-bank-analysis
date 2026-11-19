"""Recalculate repayment and a monthly snapshot from the original ASC records."""
import argparse
import csv
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from import_data import RAW_DIR, ROOT


def records(path, delimiter=","):
    with path.open(encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file, delimiter=delimiter)


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def verify(raw_dir, output_dir):
    loans = list(records(raw_dir / "loan.asc", ";"))
    statuses = list(records(output_dir / "loan_status.csv"))
    for row in statuses:
        expected = sum(loan["status"] == row["status"] for loan in loans)
        check(int(row["loan_count"]), expected, f"status {row['status']}")
    completed = [loan for loan in loans if loan["status"] in ("A", "B")]
    unpaid = sum(loan["status"] == "B" for loan in completed)
    segments = list(records(output_dir / "repayment.csv"))
    overall = next(row for row in segments if row["breakdown"] == "Overall")
    check(int(overall["completed_loans"]), len(completed), "completed loans")
    check(int(overall["unpaid_loans"]), unpaid, "unpaid loans")
    check(abs(float(overall["unpaid_rate_pct"]) - 100 * unpaid / len(completed)) < 1e-6,
          True, "completed-loan unpaid rate")
    accounts = {row["account_id"]: row["frequency"]
                for row in records(raw_dir / "account.asc", ";")}
    statement_group = [loan for loan in completed
                       if accounts[loan["account_id"]] == "POPLATEK MESICNE"]
    monthly = next(row for row in segments if row["breakdown"] == "Statement frequency"
                   and row["segment"] == "Monthly")
    check(int(monthly["completed_loans"]), len(statement_group), "monthly statement count")
    check(int(monthly["unpaid_loans"]), sum(loan["status"] == "B" for loan in statement_group),
          "monthly statement unpaid count")

    details = list(records(output_dir / "account_month.csv"))
    sample = next(row for row in details if row["balance_mom_czk"])
    account, month, prior = sample["account_id"], sample["month_start"], sample["prior_month"]
    prefixes = [datetime.strptime(value, "%Y-%m-%d").strftime("%y%m") for value in (month, prior)]
    months = {prefix: [] for prefix in prefixes}
    for row in records(raw_dir / "trans.asc", ";"):
        if row["account_id"] == account and row["date"][:4] in months:
            months[row["date"][:4]].append(row)

    def snapshot(rows):
        return max(rows, key=lambda row: (row["date"], int(row["trans_id"])))

    def flows(rows):
        inflows = sum(Decimal(row["amount"]) for row in rows if row["type"] == "PRIJEM")
        outflows = sum(Decimal(row["amount"]) for row in rows if row["type"] in ("VYDAJ", "VYBER"))
        return inflows, outflows

    txns, prior_txns = (months[prefix] for prefix in prefixes)
    latest, preceding = snapshot(txns), snapshot(prior_txns)
    inflows, outflows = flows(txns)
    prior_in, prior_out = flows(prior_txns)
    balance = Decimal(latest["balance"])
    check(sample["snapshot_trans_id"], latest["trans_id"], "snapshot transaction ID")
    check(Decimal(sample["balance_czk"]), balance, "snapshot balance")
    check(int(sample["transaction_count"]), len(txns), "raw monthly transaction count")
    check(Decimal(sample["inflow_czk"]), inflows, "raw monthly inflows")
    check(Decimal(sample["outflow_czk"]), outflows, "raw monthly outflows")
    check(Decimal(sample["net_flow_czk"]), inflows - outflows, "raw monthly net flow")
    check(Decimal(sample["balance_mom_czk"]), balance - Decimal(preceding["balance"]), "balance MoM")
    check(Decimal(sample["net_flow_mom_czk"]), inflows - outflows - prior_in + prior_out, "net flow MoM")
    gaps = 0
    for row in details:
        current = date.fromisoformat(row["month_start"])
        previous = date.fromisoformat(row["prior_month"]) if row["prior_month"] else None
        adjacent = bool(previous and 12 * (current.year - previous.year) + current.month - previous.month == 1)
        gaps += bool(previous and not adjacent)
        check(bool(row["balance_mom_czk"]), adjacent, "balance MoM continuity")
        check(bool(row["net_flow_mom_czk"]), adjacent, "flow MoM continuity")

    print(f"Raw loan check: {unpaid}/{len(completed)} unpaid ({100*unpaid/len(completed):.2f}%).")
    print(f"Raw balance check: account {account}, {month[:7]}, transaction {latest['trans_id']}, "
          f"balance CZK {balance}; inflows CZK {inflows}, outflows CZK {outflows}.")
    print(f"MoM continuity verified for {len(details):,} account-months; gaps suppressed: {gaps:,}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs")
    args = parser.parse_args()
    verify(args.raw_dir, args.output_dir)
