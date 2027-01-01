-- Compare a previous residual record cover with a new native DOI plan, 2026-12-12.
-- Inputs are DuckDB variables native_mentions, prior_witnesses, prior_candidates,
-- prior_disjoint and current_routes. For EdgeMech #321 this returns one audit row.
CREATE TEMP TABLE native_pairs AS
SELECT DISTINCT normalized_doi AS doi, bacdive_id
FROM read_parquet(getvariable('native_mentions'))
WHERE role IN ('reference_doi', 'bibliography_doi');

CREATE TEMP TABLE prior AS
SELECT doi, bacdive_id::BIGINT AS bacdive_id
FROM read_csv(getvariable('prior_witnesses'), header=true, delim='\t', quote='', escape='',
              all_varchar=true)
WHERE record_status='greedy';

CREATE TEMP TABLE current_routes AS
SELECT doi, bacdive_id::BIGINT AS bacdive_id
FROM read_csv(getvariable('current_routes'), header=true, delim=',', quote='"', escape='"',
              all_varchar=true)
WHERE scope='all_literal' AND route='supplemental_record';

CREATE TEMP TABLE prior_candidates AS
SELECT DISTINCT doi, bacdive_id::BIGINT AS bacdive_id
FROM read_csv(getvariable('prior_candidates'), header=true, delim='\t', quote='', escape='',
              all_varchar=true)
SEMI JOIN prior USING (doi);

CREATE TEMP TABLE current_candidates AS
SELECT * FROM native_pairs SEMI JOIN current_routes USING (doi);

CREATE TEMP TABLE disjoint AS
SELECT doi, bacdive_id::BIGINT AS bacdive_id
FROM read_csv(getvariable('prior_disjoint'), header=true, delim='\t', quote='', escape='',
              all_varchar=true);

SELECT
    (SELECT count(*) FROM prior) AS prior_assignment_rows,
    (SELECT count(DISTINCT doi) FROM prior) AS prior_keys,
    (SELECT count(DISTINCT bacdive_id) FROM prior) AS prior_selected,
    (SELECT count(DISTINCT doi) FROM current_routes) AS current_keys,
    (SELECT count(*) FROM (SELECT doi FROM prior EXCEPT SELECT doi FROM current_routes)) AS prior_only_keys,
    (SELECT count(*) FROM (SELECT doi FROM current_routes EXCEPT SELECT doi FROM prior)) AS current_only_keys,
    (SELECT count(*) FROM current_candidates) AS current_candidate_pairs,
    (SELECT count(DISTINCT bacdive_id) FROM current_candidates) AS current_candidate_records,
    (SELECT count(*) FROM prior_candidates ANTI JOIN current_candidates USING (doi,bacdive_id)) AS prior_only_pairs,
    (SELECT count(*) FROM current_candidates ANTI JOIN prior_candidates USING (doi,bacdive_id)) AS current_only_pairs,
    (SELECT count(*) FROM prior ANTI JOIN current_candidates USING (doi,bacdive_id)) AS missing_prior_assignments,
    (SELECT count(DISTINCT doi) FROM disjoint) AS prior_packing_keys,
    (SELECT count(*) FROM disjoint ANTI JOIN current_candidates USING (doi,bacdive_id)) AS non_native_packing_rows,
    (SELECT count(*) FROM current_candidates SEMI JOIN disjoint USING (doi)
      ANTI JOIN disjoint USING (doi,bacdive_id)) AS missing_packing_rows,
    (SELECT count(*) FROM (SELECT bacdive_id FROM disjoint GROUP BY 1
                            HAVING count(DISTINCT doi) > 1)) AS colliding_packing_records;
