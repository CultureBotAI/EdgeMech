-- Identify native DOI keys that can be reached through only one explicit
-- BacDive record in the frozen release. EdgeMech coverage audit, 2026-12-12.
-- Inputs: native_mentions (all numbered-reference and bibliography positions
-- for the selected keys, across every record), case_records (bacdive_id, role)
-- and straininfo_keys (doi). Output: one row per literal single-record key.
-- The release witness locates the record. It does not establish field ownership.

WITH single_record_keys AS (
    SELECT CASE WHEN normalized_doi IS NOT NULL AND bacdive_id IS NOT NULL
                          AND role IN ('reference_doi', 'bibliography_doi')
                THEN normalized_doi ELSE error('Invalid citation role or missing native identity') END AS doi,
           min(bacdive_id) AS bacdive_id,
           count(*) FILTER (WHERE role = 'reference_doi') AS numbered_positions,
           count(*) FILTER (WHERE role = 'bibliography_doi') AS bibliography_positions
    FROM native_mentions
    GROUP BY doi
    HAVING count(DISTINCT bacdive_id) = 1
), record_witnesses AS (
    SELECT bacdive_id,
           CASE WHEN count(DISTINCT (release_ordinal, occurrence_id, row_sha256)) = 1
                     AND count(release_ordinal) = count(*) AND count(occurrence_id) = count(*)
                     AND count(row_sha256) = count(*)
                THEN min(release_ordinal) ELSE error('Invalid single-record citation or release witness') END AS release_ordinal,
           min(occurrence_id) AS occurrence_id,
           min(row_sha256) AS row_sha256
    FROM native_mentions
    GROUP BY bacdive_id
), reached AS (
    SELECT bacdive_id,
           bool_or(CASE WHEN role IN ('authored', 'authored_and_historical') THEN true
                        WHEN role IN ('historical_only', 'reported_only') THEN false
                        ELSE error('Unknown census role') END) AS has_authored
    FROM case_records
    GROUP BY bacdive_id
)
SELECT k.doi, k.bacdive_id,
       CASE WHEN EXISTS (SELECT 1 FROM straininfo_keys s WHERE s.doi = k.doi)
            THEN 'straininfo_dataset' ELSE 'other_literal' END AS resource_group,
       CASE WHEN r.has_authored THEN 'authored'
            WHEN r.bacdive_id IS NOT NULL THEN 'other_documented' ELSE 'outside_census' END AS record_coverage,
       k.numbered_positions, k.bibliography_positions, w.release_ordinal, w.occurrence_id, w.row_sha256
FROM single_record_keys k
JOIN record_witnesses w USING (bacdive_id)
LEFT JOIN reached r USING (bacdive_id)
ORDER BY k.doi;
