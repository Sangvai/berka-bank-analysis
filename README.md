# Bank Loan Repayment & Account Activity Analysis

Account-level SQL analysis of historical Czech banking records from the PKDD’99 Discovery Challenge. It compares completed loan outcomes and tracks recorded cash flows and balances over 72 calendar months. The project uses Python, pandas, SQLite, and Matplotlib, with an optional local Streamlit view.

### Streamlit Demo
https://berka-bank-analysis-py4miktyvs4b8fckxzjroh.streamlit.app/

## Findings

1. **31 of 234 completed loans were unpaid (13.25%).** Of the other 448 loans still ongoing at observation, 45 were in debt.
2. **Unpaid rates were 10.32% (16 of 155) below CZK 100,000 and 14.29% (8 of 56) from CZK 100,000 to below 200,000.** The highest band showed 30.43% (7 of 23). Its small denominator makes the rate sensitive to individual outcomes. These are historical comparisons across groups.
3. **Monthly coverage grew from 96 active accounts in January 1993 to 4,424 in December 1998.** Over those same months, average last recorded balance was CZK 6,901.64 and CZK 44,209.53, respectively. The monthly average reflects the accounts active that month, and their mix changes over time.

**Monitoring recommendation.** Track net outflows alongside falling balances among accounts observed in both adjacent months. Display the eligible account count beside the trend, and track ongoing in-debt loans separately from completed unpaid outcomes.

![Completed-loan unpaid rates by duration, amount and statement frequency](outputs/repayment_outcomes.png)

![Monthly inflows and outflows, average last recorded balance, and contributing accounts](outputs/monthly_account_trends.png)

## Reproduce in Windows PowerShell

Use Python 3.10+ and run from the `berka-bank-analysis` folder. If the three ASC files are already in `data\raw`, start at the Python environment step. For a fresh checkout, download the source ZIP and extract it. Set `$source` to the extracted folder containing the ASC files. [Dataset source](https://github.com/jlacko/berka-dataset) · [Financial Data description PDF](https://github.com/jlacko/berka-dataset/blob/master/Financial%20Data%20description.pdf)

```powershell
$source = "$env:USERPROFILE\Downloads\berka-dataset-master"
New-Item -ItemType Directory -Force .\data\raw | Out-Null
Copy-Item -LiteralPath "$source\account.asc","$source\loan.asc","$source\trans.asc" -Destination .\data\raw

python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py import_data.py
& $py analyze.py
& $py verify_results.py
```

Launch the optional local app after generating the exports.

```powershell
& $py -m streamlit run app.py
```

Raw data, the generated SQLite database, and the account-level export are excluded from Git. Aggregate CSVs and the two charts are included so readers can review the results from the repo.

## SQL methods

| Analysis | Definition |
| --- | --- |
| Completed repayment | Join loan to the unique account ID at one row per loan. The unpaid rate is B / (A + B). A denotes a completed loan with no reported problems and B a completed unpaid loan. C denotes an ongoing loan current at observation and D an ongoing loan in debt. |
| Segment comparisons | Group by duration in months, amount bands below CZK 100,000, CZK 100,000 to below 200,000, and CZK 200,000 or more. Also group by account statement frequency. Show the denominator and flag any segment with fewer than 30 completed loans. |
| Monthly account flows | Totals use recorded transaction direction. `PRIJEM` is inflow and `VYDAJ` is outflow. The raw file also has 16,666 rows with type and operation `VYBER`, or cash withdrawal. Comparing recorded balances under date/ID ordering corroborated 12,092 of these as exact debits and zero as exact credits. The remaining 4,574 did not reconcile exactly under this ordering. The code includes recorded credits and debits as posted and infers no reversal pairs. Unknown type codes and signed source amounts stop the import. |
| Balance snapshot | Use `ROW_NUMBER()` ordered by date descending and transaction ID descending to select one post-transaction balance per account-month. Source dates have no intraday timestamp. Highest transaction ID is a deterministic tie-breaker and may differ from the actual posting order. |
| Month-over-month changes | Use `LAG()` and compare the month keys. Changes are blank when the previous observation falls outside the immediately preceding calendar month. Accounts without posted activity contribute no snapshot. |

SQLite retains all money in integer hundredths of CZK. The account-month export reports cash flows and changes in CZK. Monthly totals describe activity across accounts with at least one transaction, and the aggregate balance is the average of the selected snapshots for those accounts.

## Verification

| Raw input | Rows and unique IDs | Date range | Unmatched account IDs |
| --- | ---: | --- | ---: |
| `account.asc` | 4,500 | 1993-01-01 to 1997-12-29 | — |
| `loan.asc` | 682 | 1993-07-05 to 1998-12-08 | 0 |
| `trans.asc` | 1,056,320 | 1993-01-01 to 1998-12-31 | 0 |

The importer checks source and loaded counts, foreign keys, unique IDs, raw codes and dates. Re-running it rebuilds a staging database and copies it into the project database in a SQLite transaction after validation. SQL retains one row per loan after the account join and reconciles all transactions to the monthly totals.

The raw-record verification independently confirmed 31 unpaid loans among 234 completed loans and checked account 1 in April 1995. The selected transaction was 3530438, with a balance of CZK 17,298.20. The same check recalculated monthly inflows, outflows and consecutive-month changes. Across 185,057 account-months, 158 observations following a calendar gap had their month-over-month changes suppressed.

## Outputs

| File | Contents |
| --- | --- |
| [findings.md](outputs/findings.md) | Three findings and a monitoring recommendation |
| [repayment.csv](outputs/repayment.csv) | Completed counts, unpaid counts and rates by segment |
| [loan_status.csv](outputs/loan_status.csv) | All four loan status counts |
| [monthly_trends.csv](outputs/monthly_trends.csv) | Monthly flows, balance snapshots and account coverage |
| [transaction_codes.csv](outputs/transaction_codes.csv) | Direction and balance reconciliation diagnostic |
| `outputs/account_month.csv` | Rerunnable local export with per-account flows, balance snapshot and month-over-month changes |
