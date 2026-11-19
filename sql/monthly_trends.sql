-- Each participating account contributes exactly one snapshot to its month.
-- MoM statistics use the subset observed in both adjacent calendar months.
SELECT month_start, count(*) AS active_accounts,
       sum(transaction_count) AS transaction_count,
       round(sum(inflow_czk), 2) AS inflow_czk,
       round(sum(outflow_czk), 2) AS outflow_czk,
       round(sum(net_flow_czk), 2) AS net_flow_czk,
       avg(balance_czk) AS avg_last_recorded_balance_czk,
       count(balance_mom_czk) AS consecutive_accounts,
       avg(balance_mom_czk) AS avg_balance_mom_czk,
       avg(net_flow_mom_czk) AS avg_net_flow_mom_czk
FROM account_month
GROUP BY month_start
ORDER BY month_start;
