-- Peer group = the providers a provider is compared with.
--   1. same specialty in the same state, when that cell has enough providers;
--   2. otherwise the same specialty across all states, when large enough;
--   3. otherwise no peer group (the provider is left out of every ranking).
CREATE OR REPLACE TABLE peer_groups AS
WITH counted AS (
    SELECT
        npi,
        specialty,
        state,
        count(*) OVER (PARTITION BY specialty, state) AS n_specialty_state,
        count(*) OVER (PARTITION BY specialty)        AS n_specialty
    FROM features
)
SELECT
    npi,
    CASE
        WHEN n_specialty_state >= getvariable('min_peer_size') THEN specialty || ' | ' || state
        WHEN n_specialty >= getvariable('min_peer_size')       THEN specialty || ' | all states'
    END AS peer_group,
    CASE
        WHEN n_specialty_state >= getvariable('min_peer_size') THEN 'specialty x state'
        WHEN n_specialty >= getvariable('min_peer_size')       THEN 'specialty'
        ELSE 'none'
    END AS peer_level,
    CASE
        WHEN n_specialty_state >= getvariable('min_peer_size') THEN n_specialty_state
        WHEN n_specialty >= getvariable('min_peer_size')       THEN n_specialty
    END AS peer_size
FROM counted;
