-- Robust z-score of every feature inside the provider's peer group:
--     z = (value - peer median) / scale
-- scale = 1.4826 x MAD (median absolute deviation); when the MAD is zero
-- (more than half the group share one value) it falls back to
-- 1.253314 x mean absolute deviation. If that is zero too, or fewer than
-- min_feature_n peers have the feature, the feature is not scored (z = 0).
-- Medians are used because a few extreme billers would otherwise stretch the
-- yardstick they are measured with. z is clipped to +/- z_clip.
CREATE OR REPLACE TABLE feature_long AS
SELECT u.npi, g.peer_group, u.feature, u.value
FROM (
    UNPIVOT (
        SELECT npi, pay_per_bene, srvcs_per_bene, pay_per_service, charge_ratio,
               n_benes, drug_pay_share, top_visit_share, top_code_pay_share
        FROM features
    )
    ON pay_per_bene, srvcs_per_bene, pay_per_service, charge_ratio,
       n_benes, drug_pay_share, top_visit_share, top_code_pay_share
    INTO NAME feature VALUE value            -- NULL values are dropped here
) u
JOIN peer_groups g USING (npi)
WHERE g.peer_group IS NOT NULL;

CREATE OR REPLACE TABLE peer_stats AS
WITH med AS (
    SELECT peer_group, feature, median(value) AS med, count(*) AS n
    FROM feature_long
    GROUP BY peer_group, feature
),
dev AS (
    SELECT
        l.peer_group,
        l.feature,
        median(abs(l.value - m.med)) AS mad,
        avg(abs(l.value - m.med))    AS mean_ad
    FROM feature_long l
    JOIN med m USING (peer_group, feature)
    GROUP BY l.peer_group, l.feature
)
SELECT
    m.peer_group,
    m.feature,
    m.n,
    m.med,
    d.mad,
    d.mean_ad,
    CASE
        WHEN m.n < getvariable('min_feature_n') THEN NULL
        WHEN d.mad > 1e-12                      THEN 1.4826 * d.mad
        WHEN d.mean_ad > 1e-12                  THEN 1.253314 * d.mean_ad
    END AS scale
FROM med m
JOIN dev d USING (peer_group, feature);

CREATE OR REPLACE TABLE z_long AS
SELECT
    l.npi,
    l.feature,
    l.value,
    s.med AS peer_median,
    CASE
        WHEN s.scale IS NULL THEN 0
        ELSE greatest(least((l.value - s.med) / s.scale, getvariable('z_clip')),
                      -getvariable('z_clip'))
    END AS z
FROM feature_long l
JOIN peer_stats s USING (peer_group, feature);

-- Back to one row per provider; a feature the provider does not have is 0.
CREATE OR REPLACE TABLE z_wide AS
SELECT
    npi,
    coalesce(max(z) FILTER (WHERE feature = 'pay_per_bene'), 0)       AS z_pay_per_bene,
    coalesce(max(z) FILTER (WHERE feature = 'srvcs_per_bene'), 0)     AS z_srvcs_per_bene,
    coalesce(max(z) FILTER (WHERE feature = 'pay_per_service'), 0)    AS z_pay_per_service,
    coalesce(max(z) FILTER (WHERE feature = 'charge_ratio'), 0)       AS z_charge_ratio,
    coalesce(max(z) FILTER (WHERE feature = 'n_benes'), 0)            AS z_n_benes,
    coalesce(max(z) FILTER (WHERE feature = 'drug_pay_share'), 0)     AS z_drug_pay_share,
    coalesce(max(z) FILTER (WHERE feature = 'top_visit_share'), 0)    AS z_top_visit_share,
    coalesce(max(z) FILTER (WHERE feature = 'top_code_pay_share'), 0) AS z_top_code_pay_share
FROM z_long
GROUP BY npi;
