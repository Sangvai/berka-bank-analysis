"""Run the Berka SQL analysis and export charts, tables, and findings."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3

import pandas as pd

from import_data import DB_PATH, ROOT, SQL_DIR

os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter

OUTPUT_DIR = ROOT / "outputs"
INK = "#162b40"
TEAL = "#087f78"
RUST = "#b95035"
MUTED = "#546779"


def read_query(conn, filename):
    return pd.read_sql_query((SQL_DIR / filename).read_text(encoding="utf-8"), conn)


def run_queries(db_path):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        repayment = read_query(conn, "repayment.sql")
        statuses = read_query(conn, "loan_status.sql")
        codes = read_query(conn, "transaction_codes.sql")
        conn.execute((SQL_DIR / "account_month.sql").read_text(encoding="utf-8"))
        monthly = read_query(conn, "monthly_trends.sql")
        details = pd.read_sql_query(
            "SELECT * FROM account_month ORDER BY account_id, month_start", conn
        )
        loan_count, joined_rows, joined_ids = conn.execute("""
            SELECT (SELECT count(*) FROM loan), count(*), count(DISTINCT l.loan_id)
            FROM loan AS l JOIN account AS a USING (account_id)
        """).fetchone()
        if loan_count != joined_rows or loan_count != joined_ids:
            raise ValueError("Loan-to-account join changed the loan grain")
        ledger_count = conn.execute("SELECT count(*) FROM ledger").fetchone()[0]
        if monthly["transaction_count"].sum() != ledger_count:
            raise ValueError("Monthly aggregation did not retain all transactions")
        if details.duplicated(["account_id", "month_start"]).any():
            raise ValueError("Expected one row per account-month")

    completed = statuses.set_index("status")["loan_count"]
    for _, group in repayment.groupby("breakdown"):
        if group["completed_loans"].sum() != completed["A"] + completed["B"]:
            raise ValueError("Repayment denominator does not reconcile to A + B")
        if group["unpaid_loans"].sum() != completed["B"]:
            raise ValueError("Unpaid count does not reconcile to B")
    if repayment.empty or monthly.empty:
        raise ValueError("Expected completed loans and transaction months")
    vyber = codes[(codes["type"] == "VYBER") & (codes["zero_amount_rows"] < codes["transaction_count"])]
    if not vyber.empty and (
        vyber["debit_matches"].sum() == 0 or vyber["credit_matches"].sum() > 0
    ):
        raise ValueError("Unexpected VYBER balance evidence. Review the raw transaction codes.")
    return repayment, statuses, codes, monthly, details


def style_axis(ax, grid_axis):
    ax.set_axisbelow(True)
    ax.grid(axis=grid_axis, color="#dce5ed", linewidth=0.8)
    ax.tick_params(length=0, labelcolor=MUTED)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.xaxis.label.set_color(MUTED)
    ax.yaxis.label.set_color(MUTED)


def save_repayment_chart(data, path):
    labels = ["Duration", "Amount", "Statement frequency"]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.7), sharex=True,
                             gridspec_kw={"width_ratios": [1, 1.22, 1.03]})
    fig.subplots_adjust(left=0.09, right=0.98, top=0.76, bottom=0.22, wspace=0.75)
    fig.text(0.03, 0.92, "Completed loans with an unpaid outcome", fontsize=20,
             fontweight="bold", color=INK)
    fig.text(0.03, 0.85, "Berka PKDD’99  |  Unpaid loans (B) divided by completed loans (A + B)",
             fontsize=11, color=MUTED)
    overall = data.loc[data["breakdown"] == "Overall", "unpaid_rate_pct"].iloc[0]
    upper = max(data["unpaid_rate_pct"].max(), 6) * 1.57
    for ax, label in zip(axes, labels):
        rows = data[data["breakdown"] == label]
        y = range(len(rows))
        colors = [TEAL if not small else "#8298a7" for small in rows["small_segment"]]
        ax.barh(y, rows["unpaid_rate_pct"], color=colors, height=0.54)
        ax.set_yticks(list(y), rows["segment"].str.replace(" CZK", "", regex=False)
                      if label == "Amount" else rows["segment"], fontsize=9)
        ax.set_title("Amount (CZK)" if label == "Amount" else label, loc="left",
                     fontsize=12, fontweight="bold", color=INK, pad=13)
        ax.axvline(overall, color=RUST, linestyle="--", linewidth=1.1)
        ax.set_xlim(0, upper)
        ax.xaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
        ax.invert_yaxis()
        for pos, row in enumerate(rows.itertuples()):
            ax.annotate(f"{row.unpaid_rate_pct:.1f}%  (n={row.completed_loans})",
                        (row.unpaid_rate_pct, pos), xytext=(5, 0),
                        textcoords="offset points", va="center", fontsize=8.5, color=INK,
                        bbox=dict(facecolor="white", edgecolor="none", pad=1))
        style_axis(ax, "x")
    fig.text(0.03, 0.07, f"Dashed line: overall {overall:.1f}%  |  n: completed loans  |  Gray: fewer than 30 completed loans",
             fontsize=10, color=MUTED)
    fig.savefig(path, dpi=175, facecolor="white")
    plt.close(fig)


def save_monthly_chart(data, path):
    months = pd.to_datetime(data["month_start"])
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(11, 8))
    fig.subplots_adjust(left=0.13, right=0.96, top=0.81, bottom=0.13, hspace=0.54)
    fig.text(0.055, 0.925, "Monthly account activity", fontsize=22,
             fontweight="bold", color=INK)
    fig.text(0.055, 0.883,
             "Each month includes accounts with at least one recorded transaction.",
             fontsize=11, color=MUTED)
    flows, balances, coverage = axes
    flows.plot(months, data["inflow_czk"] / 1e6, color=TEAL, label="Inflows", linewidth=1.9)
    flows.plot(months, data["outflow_czk"] / 1e6, color=RUST, label="Outflows", linewidth=1.9)
    flows.legend(loc="upper left", frameon=False, ncol=2)
    flows.set(ylabel="Million CZK", ylim=(0, None))
    balances.plot(months, data["avg_last_recorded_balance_czk"] / 1000, color=TEAL, linewidth=2)
    balances.set(ylabel="Thousand CZK")
    coverage.fill_between(months, data["active_accounts"], color="#d6e7ef")
    coverage.plot(months, data["active_accounts"], color="#306283", linewidth=1.6)
    coverage.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}"))
    coverage.set(ylabel="Accounts", ylim=(0, None))
    titles = ("Total recorded flows", "Average last recorded balance", "Accounts contributing each month")
    for ax, title in zip(axes, titles):
        ax.set_title(title, loc="left", fontsize=12, color=INK, fontweight="bold", pad=8)
        style_axis(ax, "y")
    fig.text(0.055, 0.036,
             "One balance snapshot per active account-month. The set of contributing accounts can change.",
             fontsize=10, color=MUTED)
    coverage.xaxis.set_major_locator(mdates.YearLocator())
    coverage.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    coverage.set_xlim(months.iloc[0] - pd.Timedelta(days=12), months.iloc[-1] + pd.Timedelta(days=12))
    fig.savefig(path, dpi=175, facecolor="white")
    plt.close(fig)


def rate(row):
    return f"{row.unpaid_rate_pct:.2f}% ({row.unpaid_loans:,}/{row.completed_loans:,})"


def findings(repayment, statuses, monthly):
    overall = repayment[repayment["breakdown"] == "Overall"].iloc[0]
    counts = statuses.set_index("status")["loan_count"]
    amount = repayment[(repayment["breakdown"] == "Amount") &
                       (repayment["completed_loans"] >= 30)]
    if len(amount) >= 2:
        low = amount.loc[amount["unpaid_rate_pct"].idxmin()]
        high = amount.loc[amount["unpaid_rate_pct"].idxmax()]
        if low.segment != high.segment:
            segment_finding = (
                f"Across amount bands with at least 30 completed loans, historical unpaid rates "
                f"ranged from {rate(low)} for **{low.segment}** to {rate(high)} for "
                f"**{high.segment}**. Other loan characteristics may contribute to the difference."
            )
        else:
            segment_finding = f"The {len(amount)} amount bands with at least 30 loans all had an unpaid rate of {low.unpaid_rate_pct:.2f}%."
    else:
        segment_finding = (
            f"Only {len(amount)} amount band(s) had at least 30 completed loans. "
            "The band-level rates have limited support for comparison."
        )
    start, end = monthly.iloc[0], monthly.iloc[-1]
    return f"""# Findings

1. **Historical loan outcomes.** The completed-loan unpaid rate was {rate(overall)}. Another {counts['C'] + counts['D']:,} loans were ongoing at observation, including {counts['D']:,} with borrowers in debt (D).
2. **Differences by loan size.** {segment_finding}
3. **Changing account coverage.** From {start.month_start[:7]} to {end.month_start[:7]}, recorded activity covered {start.active_accounts:,} and {end.active_accounts:,} accounts, respectively. Average last recorded balances were CZK {start.avg_last_recorded_balance_czk:,.2f} and CZK {end.avg_last_recorded_balance_czk:,.2f} in those months. Coverage and account mix can influence that comparison.

**Monitoring recommendation.** Track monthly net outflows and declining balances together, using accounts recorded in both adjacent months and displaying the eligible account count. Keep completed unpaid outcomes and ongoing in-debt cases on separate lines and show each count beside its denominator. Use these metrics to prioritize review of aggregate trends and validate alert thresholds on newer data before operational use.
"""


def export_analysis(db_path, output_dir):
    repayment, statuses, codes, monthly, details = run_queries(db_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in [("repayment", repayment), ("loan_status", statuses),
                       ("transaction_codes", codes), ("monthly_trends", monthly),
                       ("account_month", details)]:
        data.to_csv(output_dir / f"{name}.csv", index=False, float_format="%.6f")
    save_repayment_chart(repayment, output_dir / "repayment_outcomes.png")
    save_monthly_chart(monthly, output_dir / "monthly_account_trends.png")
    report = findings(repayment, statuses, monthly)
    (output_dir / "findings.md").write_text(report, encoding="utf-8")
    print(f"Exported {len(details):,} account-months across {len(monthly):,} calendar months.")
    print(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    try:
        export_analysis(args.db, args.output_dir)
    except (OSError, ValueError, sqlite3.Error, pd.errors.DatabaseError) as error:
        parser.exit(1, f"Analysis failed: {error}\n")


if __name__ == "__main__":
    main()
