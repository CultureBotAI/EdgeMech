-- Expand a dated supplemental DOI plan into all its native record candidates.
-- EdgeMech coverage audit, 2026-12-12. Supply the pinned plan, native_mentions,
-- record_witnesses, release_locators and case_records as DuckDB tables/views.
-- Supply a pilot_doi() SQL macro returning one literal key or NULL for the full replay.
-- Output: one sorted (scope, doi, bacdive_id) triple per native record.

CREATE TEMP TABLE selected_keys AS
SELECT scope, doi, bacdive_id AS prior_record, record_witness_ordinal,
       record_witness_occurrence_id, record_witness_row_sha256
FROM prior_plan
WHERE route = 'supplemental_record'
  AND (pilot_doi() IS NULL OR doi = pilot_doi());

SELECT CASE WHEN count(*) > 0 AND count(*) = count(DISTINCT (scope,doi))
                 AND count(*) FILTER (WHERE scope IS NULL OR doi IS NULL
                     OR scope NOT IN ('all_literal', 'excluding_straininfo')) = 0
            THEN true ELSE error('Empty or invalid supplemental selection') END
FROM selected_keys;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM prior_plan p JOIN selected_keys k USING (scope, doi)
    GROUP BY p.scope, p.doi HAVING count(*) <> 1
) THEN true ELSE error('Conflicting prior routes for a selected key') END;

CREATE TEMP TABLE native_candidates AS
SELECT DISTINCT m.normalized_doi AS doi, m.bacdive_id, m.record_index,
       m.release_ordinal, m.occurrence_id, m.row_sha256, m.locator_role,
       m.locator_token_index, m.locator_token, m.locator_start_char, m.locator_end_char
FROM native_mentions m
WHERE m.normalized_doi IN (SELECT doi FROM selected_keys)
  AND CASE WHEN m.role IN ('reference_doi', 'bibliography_doi') THEN true
           ELSE error('Unexpected native mention role') END;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM native_candidates n
    WHERE n.bacdive_id IS NULL OR n.record_index IS NULL OR n.release_ordinal IS NULL
       OR n.occurrence_id IS NULL OR n.row_sha256 IS NULL OR n.locator_role IS NULL
       OR n.locator_token_index IS NULL OR n.locator_token IS NULL
       OR n.locator_start_char IS NULL OR n.locator_end_char IS NULL
       OR NOT EXISTS (
        SELECT 1 FROM record_witnesses w
        WHERE (n.bacdive_id, n.record_index, n.release_ordinal, n.occurrence_id,
               n.row_sha256, n.locator_role, n.locator_token_index, n.locator_token,
               n.locator_start_char, n.locator_end_char)
            = (w.bacdive_id, w.record_index, w.release_ordinal, w.occurrence_id,
               w.row_sha256, w.locator_role, w.locator_token_index, w.locator_token,
               w.locator_start_char, w.locator_end_char))
       OR NOT EXISTS (
        SELECT 1 FROM release_locators r WHERE r.row_number = n.release_ordinal
          AND r.occurrence_id = n.occurrence_id AND r.bacdive_id = n.bacdive_id
          AND r.locator_role = n.locator_role)
) THEN true ELSE error('Native candidate lacks a matching witness or release locator') END;

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM selected_keys k WHERE NOT EXISTS (
        SELECT 1 FROM native_candidates n WHERE n.doi = k.doi
          AND n.bacdive_id = k.prior_record AND n.release_ordinal = k.record_witness_ordinal
          AND n.occurrence_id = k.record_witness_occurrence_id
          AND n.row_sha256 = k.record_witness_row_sha256)
) THEN true ELSE error('Prior selected record or release witness missing') END;

CREATE TEMP TABLE supplemental_candidates AS
SELECT DISTINCT k.scope, k.doi, n.bacdive_id
FROM selected_keys k JOIN native_candidates n USING (doi);

SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM supplemental_candidates c WHERE
       EXISTS (SELECT 1 FROM case_records r WHERE r.bacdive_id = c.bacdive_id)
       OR EXISTS (SELECT 1 FROM prior_plan p WHERE p.route = 'required_record'
           AND p.scope = c.scope AND p.bacdive_id = c.bacdive_id)
) THEN true ELSE error('Supplemental key reaches a census or required record') END;

SELECT scope, doi, bacdive_id
FROM supplemental_candidates
ORDER BY scope, doi, bacdive_id;
