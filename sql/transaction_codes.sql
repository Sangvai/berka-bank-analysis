-- Diagnostic for the extra VYBER type seen in Berka releases. Compare
-- direction with balance deltas where date/ID ordering allows reconciliation.
WITH preceding AS (
    SELECT type, operation, amount_minor, balance_minor,
           lag(balance_minor) OVER (
               PARTITION BY account_id ORDER BY trans_date, trans_id
           ) AS previous_balance
    FROM ledger
)
SELECT type, operation, count(*) AS transaction_count,
       sum(amount_minor = 0) AS zero_amount_rows,
       sum(amount_minor > 0 AND balance_minor - previous_balance = -amount_minor) AS debit_matches,
       sum(amount_minor > 0 AND balance_minor - previous_balance = amount_minor) AS credit_matches,
       sum(previous_balance IS NULL) AS no_prior_transaction
FROM preceding
GROUP BY type, operation
ORDER BY type, operation;
