-- Build one explicit BacDive record route for each literal DOI in the scope.
-- EdgeMech, 2026-12-12. Inputs: native_mentions, case_records, straininfo_keys
-- and single_record_targets from the sibling per-DOI query on the same inputs.
-- The temporary doi_record_plan table retains the chosen routes. Each scope
-- has its own target set. The output describes potential record coverage.

CREATE TEMP TABLE doi_record_plan AS
WITH scopes(scope) AS (VALUES ('all_literal'), ('excluding_straininfo')),
required_records AS (
    SELECT DISTINCT s.scope, t.bacdive_id
    FROM single_record_targets t
    CROSS JOIN scopes s
    WHERE t.record_coverage = 'outside_census'
      AND (s.scope = 'all_literal' OR t.resource_group = 'other_literal')
), linked_records AS (
    SELECT DISTINCT bacdive_id FROM case_records
), native_keys_and_records AS (
    SELECT DISTINCT CASE WHEN normalized_doi IS NOT NULL AND bacdive_id IS NOT NULL
                              AND role IN ('reference_doi', 'bibliography_doi')
                         THEN normalized_doi ELSE error('Invalid citation role or missing native identity') END AS doi,
                    bacdive_id
    FROM native_mentions
), routes AS (
    SELECT s.scope, n.doi, n.bacdive_id,
           CASE WHEN c.bacdive_id IS NOT NULL THEN 1
                WHEN r.bacdive_id IS NOT NULL THEN 2 ELSE 3 END AS priority
    FROM native_keys_and_records n
    CROSS JOIN scopes s
    LEFT JOIN linked_records c ON c.bacdive_id = n.bacdive_id
    LEFT JOIN required_records r ON r.scope = s.scope AND r.bacdive_id = n.bacdive_id
    WHERE s.scope = 'all_literal' OR NOT EXISTS (SELECT 1 FROM straininfo_keys k WHERE k.doi = n.doi)
), preferred AS (
    SELECT * FROM routes
    QUALIFY priority = min(priority) OVER (PARTITION BY scope, doi)
), scored AS (
    -- Prefer records that also hold other keys needing the same route.
    SELECT *, count(*) OVER (PARTITION BY scope, priority, bacdive_id) AS keys_at_record
    FROM preferred
)
SELECT scope, doi, bacdive_id, CASE priority WHEN 1 THEN 'in_census'
                              WHEN 2 THEN 'required_record' ELSE 'supplemental_record' END AS route
FROM scored
QUALIFY row_number() OVER (PARTITION BY scope, doi ORDER BY keys_at_record DESC, bacdive_id) = 1;

WITH scopes(scope) AS (VALUES ('all_literal'), ('excluding_straininfo'))
SELECT s.scope, count(p.doi) AS literal_doi_keys,
       count(*) FILTER (WHERE p.route = 'in_census') AS already_on_census_records,
       (SELECT count(*) FROM single_record_targets t WHERE t.record_coverage = 'outside_census'
          AND (s.scope = 'all_literal' OR t.resource_group = 'other_literal')) AS unseen_single_record_keys,
       count(DISTINCT p.bacdive_id) FILTER (WHERE p.route = 'required_record') AS required_additional_records,
       count(*) FILTER (WHERE p.route = 'required_record') AS newly_reachable_via_required_records,
       count(*) FILTER (WHERE p.route = 'supplemental_record') AS remaining_elsewhere,
       count(DISTINCT p.bacdive_id) FILTER (WHERE p.route = 'supplemental_record') AS supplemental_records_in_plan
FROM scopes s
LEFT JOIN doi_record_plan p USING (scope)
GROUP BY s.scope ORDER BY s.scope;
