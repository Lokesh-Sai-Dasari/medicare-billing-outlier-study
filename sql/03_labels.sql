-- Label every billing provider against the exclusion list.
--   later   = first excluded AFTER the billing year  (what the scores try to find)
--   already = first excluded in or before the billing year (dropped from the test)
--   none    = not on the list with a matching NPI
CREATE OR REPLACE TABLE labels AS
SELECT
    p.npi,
    e.first_excl_date,
    CASE
        WHEN e.first_excl_date IS NULL THEN 'none'
        WHEN e.first_excl_date > getvariable('billing_year_end') THEN 'later'
        ELSE 'already'
    END                                              AS label_status,
    coalesce(e.billing_related, false)               AS billing_related
FROM providers p
LEFT JOIN exclusions e USING (npi);
