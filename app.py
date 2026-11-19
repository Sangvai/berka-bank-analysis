"""Local Streamlit view of the Berka SQL exports."""
from pathlib import Path

import pandas as pd
import streamlit as st

OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"

st.set_page_config(page_title="Bank Loan Repayment & Account Activity Analysis", layout="wide")
st.title("Bank Loan Repayment & Account Activity Analysis")
st.caption("Berka PKDD’99 · Czech banking records · 1993–1998")

required = ["loan_status.csv", "repayment.csv", "monthly_trends.csv"]
if not all((OUTPUT_DIR / name).is_file() for name in required):
    st.error("Run python analyze.py after importing the Berka files.")
    st.stop()

statuses = pd.read_csv(OUTPUT_DIR / "loan_status.csv").set_index("status")["loan_count"]
repayment = pd.read_csv(OUTPUT_DIR / "repayment.csv")
months = pd.read_csv(OUTPUT_DIR / "monthly_trends.csv", parse_dates=["month_start"])
overall = repayment.loc[repayment["breakdown"] == "Overall"].iloc[0]

completed, unpaid, ongoing = st.columns(3)
completed.metric("Completed loans", f"{overall.completed_loans:,}")
unpaid.metric("Completed-loan unpaid rate", f"{overall.unpaid_rate_pct:.2f}%",
              help=f"{overall.unpaid_loans:,} unpaid / {overall.completed_loans:,} completed.")
ongoing.metric("Ongoing loans in debt", f"{statuses['D']:,} of {statuses['C'] + statuses['D']:,}")

loans_tab, activity_tab = st.tabs(["Repayment", "Account activity"])
with loans_tab:
    dimension = st.selectbox("Breakdown", ["Duration", "Amount", "Statement frequency"])
    table = repayment.loc[repayment["breakdown"] == dimension,
                          ["segment", "completed_loans", "unpaid_loans", "unpaid_rate_pct"]]
    st.dataframe(
        table, hide_index=True, column_config={
            "segment": "Segment",
            "completed_loans": "Completed loans",
            "unpaid_loans": "Unpaid loans",
            "unpaid_rate_pct": st.column_config.NumberColumn("Unpaid rate (%)", format="%.2f"),
        },
    )
    st.caption("Segments with fewer than 30 completed loans are sensitive to individual outcomes.")

with activity_tab:
    options = months["month_start"].dt.strftime("%Y-%m").tolist()
    start, end = st.select_slider("Month range", options=options, value=(options[0], options[-1]))
    selected = months.loc[months["month_start"].dt.strftime("%Y-%m").between(start, end)]
    selected = selected.set_index("month_start")
    st.line_chart(
        selected[["inflow_czk", "outflow_czk", "net_flow_czk"]].rename(columns={
            "inflow_czk": "Inflows", "outflow_czk": "Outflows", "net_flow_czk": "Net flow"}),
        x_label="Month", y_label="CZK",
    )
    balance, coverage = st.columns(2)
    with balance:
        st.line_chart(selected["avg_last_recorded_balance_czk"], x_label="Month",
                      y_label="Average last recorded balance (CZK)")
    with coverage:
        st.line_chart(selected["active_accounts"], x_label="Month", y_label="Active accounts")
    st.caption("Each point includes accounts with recorded activity that month. "
               "Each of those accounts contributes one balance snapshot.")
