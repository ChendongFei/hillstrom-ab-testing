-- Lift of each arm against the no-email control, plus the SRM check, in SQL.
-- Denominator: every assigned customer (intent to treat).
-- The analysis asserts that abs_lift here equals the Python estimate.
WITH arm AS (
    SELECT segment,
           COUNT(*)                AS n,
           SUM(conversion)         AS conversions,
           AVG(conversion * 1.0)   AS conversion_rate
    FROM customers
    GROUP BY segment
),
with_control AS (
    SELECT arm.*,
           MAX(CASE WHEN segment = 'No E-Mail' THEN conversion_rate END) OVER () AS control_rate,
           SUM(n) OVER ()                                                       AS total_n,
           COUNT(*) OVER ()                                                     AS n_arms
    FROM arm
)
SELECT segment,
       n,
       conversions,
       conversion_rate,
       conversion_rate - control_rate                     AS abs_lift,
       conversion_rate / control_rate - 1                 AS relative_lift,
       10000 * (conversion_rate - control_rate)           AS extra_purchases_per_10k,
       n * 1.0 / total_n                                  AS allocation_share,
       -- Pearson SRM component; summed over arms it is the chi-square statistic.
       (n - total_n * 1.0 / n_arms) * (n - total_n * 1.0 / n_arms)
           / (total_n * 1.0 / n_arms)                     AS srm_chisq_component
FROM with_control
ORDER BY segment;
