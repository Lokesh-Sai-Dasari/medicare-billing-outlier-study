-- The table the rankings are built from: every provider that has a peer group
-- and was not already excluded in or before the billing year.
--   peer_z_mean = average of the eight z-scores, counting only the part above
--                 the peer median (billing LESS than peers is not suspicious)
--   peer_z_max  = the single largest z-score (sensitivity check)
CREATE OR REPLACE TABLE scores AS
SELECT
    f.npi,
    f.entity_code,
    f.state,
    f.specialty,
    g.peer_group,
    g.peer_level,
    g.peer_size,
    f.total_payment,
    f.raw_n_benes,
    f.raw_pay_per_bene,
    f.raw_srvcs_per_bene,
    z.z_pay_per_bene,
    z.z_srvcs_per_bene,
    z.z_pay_per_service,
    z.z_charge_ratio,
    z.z_n_benes,
    z.z_drug_pay_share,
    z.z_top_visit_share,
    z.z_top_code_pay_share,
    ( greatest(z.z_pay_per_bene, 0) + greatest(z.z_srvcs_per_bene, 0)
    + greatest(z.z_pay_per_service, 0) + greatest(z.z_charge_ratio, 0)
    + greatest(z.z_n_benes, 0) + greatest(z.z_drug_pay_share, 0)
    + greatest(z.z_top_visit_share, 0) + greatest(z.z_top_code_pay_share, 0) ) / 8.0
                                                        AS peer_z_mean,
    greatest(z.z_pay_per_bene, z.z_srvcs_per_bene, z.z_pay_per_service,
             z.z_charge_ratio, z.z_n_benes, z.z_drug_pay_share,
             z.z_top_visit_share, z.z_top_code_pay_share)   AS peer_z_max,
    CASE WHEN l.label_status = 'later' THEN 1 ELSE 0 END    AS later_excluded,
    CASE WHEN l.label_status = 'later' AND l.billing_related THEN 1 ELSE 0 END
                                                            AS later_excluded_billing
FROM features f
JOIN peer_groups g USING (npi)
JOIN z_wide z USING (npi)
JOIN labels l USING (npi)
WHERE g.peer_group IS NOT NULL
  AND l.label_status <> 'already';
