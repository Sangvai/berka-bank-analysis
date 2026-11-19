-- Grain before aggregation is one row per loan. The account primary key
-- prevents fan-out. No transaction rows enter the repayment denominator.
WITH completed AS (
    SELECT l.loan_id, l.status, l.duration_months,
           CASE
               WHEN l.amount_minor < 10000000 THEN 1
               WHEN l.amount_minor < 20000000 THEN 2
               ELSE 3
           END AS amount_band,
           a.frequency
    FROM loan AS l
    JOIN account AS a USING (account_id)
    WHERE l.status IN ('A', 'B')
),
segments AS (
    SELECT 'Overall' AS breakdown, 'All completed loans' AS segment,
           0 AS sort_order, status
    FROM completed
    UNION ALL
    SELECT 'Duration', printf('%d months', duration_months), duration_months, status
    FROM completed
    UNION ALL
    SELECT 'Amount',
           CASE amount_band WHEN 1 THEN '< 100,000 CZK'
                            WHEN 2 THEN '100,000 to < 200,000 CZK'
                            ELSE '200,000+ CZK' END,
           amount_band, status
    FROM completed
    UNION ALL
    SELECT 'Statement frequency',
           CASE frequency WHEN 'POPLATEK MESICNE' THEN 'Monthly'
                          WHEN 'POPLATEK TYDNE' THEN 'Weekly'
                          ELSE 'After transaction' END,
           CASE frequency WHEN 'POPLATEK MESICNE' THEN 1
                          WHEN 'POPLATEK TYDNE' THEN 2 ELSE 3 END,
           status
    FROM completed
)
SELECT breakdown, segment, count(*) AS completed_loans,
       sum(status = 'B') AS unpaid_loans,
       100.0 * sum(status = 'B') / count(*) AS unpaid_rate_pct,
       count(*) < 30 AS small_segment
FROM segments
GROUP BY breakdown, segment, sort_order
ORDER BY CASE breakdown WHEN 'Overall' THEN 0 WHEN 'Duration' THEN 1
                        WHEN 'Amount' THEN 2 ELSE 3 END, sort_order;
