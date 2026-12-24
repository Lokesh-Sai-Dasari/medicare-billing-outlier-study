-- HHS OIG List of Excluded Individuals/Entities (LEIE).
-- Most rows have no NPI (the placeholder is ten zeros) and cannot be matched.
CREATE OR REPLACE TABLE exclusions_raw AS
SELECT
    NPI                                              AS npi,
    trim(EXCLTYPE)                                   AS excl_type,
    CAST(TRY_STRPTIME(EXCLDATE, '%Y%m%d') AS DATE)   AS excl_date
FROM read_csv(getvariable('exclusions_csv'), header = true, all_varchar = true);

-- One row per NPI: the first exclusion date, and whether any exclusion after
-- the billing year was of a billing-related type. That grouping is this
-- project's own reading of the exclusion authorities:
--   1128a1 conviction for a program-related crime
--   1128a3 felony conviction for health care fraud
--   1128b1 misdemeanor conviction for health care fraud
--   1128b6 claims for excessive charges or unnecessary services
--   1128b7 fraud, kickbacks and other prohibited activities
CREATE OR REPLACE TABLE exclusions AS
SELECT
    npi,
    min(excl_date)                                   AS first_excl_date,
    coalesce(bool_or(excl_type IN ('1128a1', '1128a3', '1128b1', '1128b6', '1128b7'))
        FILTER (WHERE excl_date > getvariable('billing_year_end')), false)
                                                     AS billing_related,
    count(*)                                         AS n_rows
FROM exclusions_raw
WHERE npi IS NOT NULL
  AND npi <> '0000000000'
  AND excl_date IS NOT NULL
GROUP BY npi;
