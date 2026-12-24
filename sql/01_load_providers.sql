-- One row per provider (NPI) for the billing year, from the CMS
-- "Medicare Physician & Other Practitioners - by Provider" file.
-- Only billing totals, specialty and state are read. Names, street
-- addresses and patient demographics are deliberately left out.
CREATE OR REPLACE TABLE providers AS
SELECT
    Rndrng_NPI                                AS npi,
    Rndrng_Prvdr_Ent_Cd                       AS entity_code,   -- I = individual, O = organisation
    Rndrng_Prvdr_State_Abrvtn                 AS state,
    Rndrng_Prvdr_Type                         AS specialty,
    TRY_CAST(Tot_Benes AS DOUBLE)             AS n_benes,
    TRY_CAST(Tot_Srvcs AS DOUBLE)             AS n_services,
    TRY_CAST(Tot_Sbmtd_Chrg AS DOUBLE)        AS submitted_charge,
    TRY_CAST(Tot_Mdcr_Alowd_Amt AS DOUBLE)    AS allowed_amount,
    TRY_CAST(Tot_Mdcr_Pymt_Amt AS DOUBLE)     AS total_payment,
    TRY_CAST(Tot_Mdcr_Stdzd_Amt AS DOUBLE)    AS standardized_payment,
    TRY_CAST(Drug_Mdcr_Pymt_Amt AS DOUBLE)    AS drug_payment   -- NULL when CMS suppressed it
FROM read_csv(getvariable('providers_csv'), header = true, all_varchar = true)
WHERE Rndrng_Prvdr_Cntry = 'US'
  AND Rndrng_Prvdr_State_Abrvtn NOT IN ('XX', 'ZZ')   -- unknown / foreign
  AND Rndrng_Prvdr_Type IS NOT NULL
  AND TRY_CAST(Tot_Benes AS DOUBLE) > 0
  AND TRY_CAST(Tot_Srvcs AS DOUBLE) > 0;
