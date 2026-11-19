-- Run once per analysis. All transaction amounts are stored in hundredths of CZK.
CREATE TEMP TABLE account_month AS
WITH ranked AS (
    SELECT account_id, month_start, trans_date, trans_id, type, amount_minor, balance_minor,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, month_start
               ORDER BY trans_date DESC, trans_id DESC
           ) AS snapshot_rank
    FROM ledger
),
monthly AS (
    SELECT account_id, month_start, count(*) AS transaction_count,
           sum(CASE WHEN type = 'PRIJEM' THEN amount_minor ELSE 0 END) AS inflow_minor,
           sum(CASE WHEN type IN ('VYDAJ', 'VYBER') THEN amount_minor ELSE 0 END) AS outflow_minor,
           max(CASE WHEN snapshot_rank = 1 THEN balance_minor END) AS balance_minor,
           max(CASE WHEN snapshot_rank = 1 THEN trans_id END) AS snapshot_trans_id,
           max(CASE WHEN snapshot_rank = 1 THEN trans_date END) AS snapshot_date,
           sum(type = 'VYBER') AS vyber_rows
    FROM ranked
    GROUP BY account_id, month_start
),
flows AS (
    SELECT *, inflow_minor - outflow_minor AS net_flow_minor FROM monthly
),
previous AS (
    SELECT *,
           LAG(month_start) OVER account_history AS prior_month,
           LAG(net_flow_minor) OVER account_history AS prior_net_minor,
           LAG(balance_minor) OVER account_history AS prior_balance_minor
    FROM flows
    WINDOW account_history AS (PARTITION BY account_id ORDER BY month_start)
)
SELECT account_id, month_start, transaction_count, snapshot_date, snapshot_trans_id, vyber_rows,
       inflow_minor / 100.0 AS inflow_czk, outflow_minor / 100.0 AS outflow_czk,
       net_flow_minor / 100.0 AS net_flow_czk, balance_minor / 100.0 AS balance_czk,
       prior_month,
       CASE WHEN prior_month = date(month_start, '-1 month')
            THEN (net_flow_minor - prior_net_minor) / 100.0 END AS net_flow_mom_czk,
       CASE WHEN prior_month = date(month_start, '-1 month')
            THEN (balance_minor - prior_balance_minor) / 100.0 END AS balance_mom_czk
FROM previous;
