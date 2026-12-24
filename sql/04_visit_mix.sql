-- Two features that need the service-level file
-- ("by Provider and Service": one row per provider, billing code and place).
--   office_visits      = office / outpatient visit services (codes 99201-99205, 99211-99215)
--   top_level_visits   = the level-5 codes among them (99205, 99215), the most expensive level
--   top_code_pay_share = share of the provider's payment that comes from one billing code
-- CMS leaves out any line with 10 or fewer patients, so these are computed on
-- the published lines only.
CREATE OR REPLACE TABLE visit_mix AS
WITH lines AS (
    SELECT
        Rndrng_NPI                                    AS npi,
        HCPCS_Cd                                      AS code,
        TRY_CAST(Tot_Srvcs AS DOUBLE)                 AS services,
        TRY_CAST(Tot_Srvcs AS DOUBLE)
            * TRY_CAST(Avg_Mdcr_Pymt_Amt AS DOUBLE)   AS payment
    FROM read_csv(getvariable('services_csv'), header = true, all_varchar = true)
),
by_code AS (
    SELECT npi, code, sum(services) AS services, sum(payment) AS payment
    FROM lines
    GROUP BY npi, code
)
SELECT
    npi,
    coalesce(sum(services) FILTER (WHERE code IN (
        '99201', '99202', '99203', '99204', '99205',
        '99211', '99212', '99213', '99214', '99215')), 0)   AS office_visits,
    coalesce(sum(services) FILTER (WHERE code IN ('99205', '99215')), 0)
                                                            AS top_level_visits,
    max(payment) / nullif(sum(payment), 0)                  AS top_code_pay_share,
    count(*)                                                AS n_codes_published
FROM by_code
GROUP BY npi;
