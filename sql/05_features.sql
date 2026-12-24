-- Billing features, one row per provider. Ratios that are strongly skewed are
-- put on a log scale so that "twice the peer median" and "half the peer
-- median" sit the same distance from the middle. A NULL means the feature is
-- not available for that provider and it then counts as "no evidence" (z = 0).
-- Payment features use the CMS standardized amount, which removes regional
-- price differences, so a provider is not flagged for working in a costly area.
CREATE OR REPLACE TABLE features AS
SELECT
    p.npi,
    p.entity_code,
    p.state,
    p.specialty,
    p.total_payment,
    p.n_benes                                              AS raw_n_benes,
    p.standardized_payment / p.n_benes                     AS raw_pay_per_bene,
    p.n_services / p.n_benes                               AS raw_srvcs_per_bene,
    ln(1 + greatest(p.standardized_payment, 0) / p.n_benes)      AS pay_per_bene,
    ln(1 + p.n_services / p.n_benes)                             AS srvcs_per_bene,
    ln(1 + greatest(p.standardized_payment, 0) / p.n_services)   AS pay_per_service,
    CASE WHEN p.allowed_amount > 0 AND p.submitted_charge > 0
         THEN ln(p.submitted_charge / p.allowed_amount) END      AS charge_ratio,
    ln(p.n_benes)                                                AS n_benes,
    CASE WHEN p.total_payment > 0 AND p.drug_payment IS NOT NULL
         THEN p.drug_payment / p.total_payment END               AS drug_pay_share,
    CASE WHEN v.office_visits >= getvariable('min_office_visits')
         THEN v.top_level_visits / v.office_visits END           AS top_visit_share,
    v.top_code_pay_share                                         AS top_code_pay_share
FROM providers p
LEFT JOIN visit_mix v USING (npi);
