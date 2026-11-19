WITH codes(status, stage, outcome) AS (
    VALUES ('A', 'Completed', 'Completed without problems'),
           ('B', 'Completed', 'Completed with unpaid loan'),
           ('C', 'Ongoing', 'Current at observation'),
           ('D', 'Ongoing', 'In debt at observation')
)
SELECT c.status, c.stage, c.outcome, count(l.loan_id) AS loan_count
FROM codes AS c
LEFT JOIN loan AS l ON l.status = c.status
GROUP BY c.status, c.stage, c.outcome
ORDER BY c.status;
