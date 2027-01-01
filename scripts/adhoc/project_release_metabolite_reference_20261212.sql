-- EdgeMech #321, 2026-12-12. Produce an identity-only TSV for selected metabolite
-- utilization rows from the September release. Verify the input hashes separately.
-- Define owners (the retained owner JSONL filtered by DOI and optional pilot ordinal),
-- physical (the corresponding census Parquet), native (json from read_json_objects
-- of the original BacDive array), and labels (id, name from released nodes).
-- Define expected as one row containing the requested INTEGER or BIGINT count n. Run one
-- original first and inspect it, then repeat with the complete selected population.
SET threads = 1;

WITH targets AS (
    SELECT o.*, matched[1] AS hit, try_cast(split_part(matched[1].item, '/', 2) AS BIGINT) AS idx
    FROM owners o
), numbered AS (
    SELECT targets.*, p.source_row, p.occurrence_id AS physical_id, p.row_sha256 AS physical_sha,
           string_split(decode(p.source_row), chr(9)) AS cols
    FROM targets LEFT JOIN physical p ON p.row_number = ordinal
), records AS (
    SELECT row_number() OVER () - 1 AS idx, json AS doc FROM native
), located AS (
    SELECT numbered.*, doc, cols[1] AS subject, cols[2] AS predicate, cols[3] AS object,
           '/Physiology and metabolism/metabolite utilization/' || hit.position[2]::VARCHAR AS field_path,
           json_extract(doc, regexp_replace(hit.item, '^/[0-9]+', '')) AS cited,
           json_extract_string(doc, '/General/BacDive-ID') AS strain
    FROM numbered LEFT JOIN records USING (idx)
), data AS (
    SELECT located.*, json_extract(doc, field_path) AS field, s.name AS subject_label,
           p.name AS predicate_label, o.name AS object_label
    FROM located LEFT JOIN labels s ON s.id = subject
    LEFT JOIN labels p ON p.id = predicate LEFT JOIN labels o ON o.id = object
), measured AS (
    SELECT data.*, json_extract_string(field, '/metabolite') AS substrate,
           json_extract_string(field, '/utilization activity') AS activity,
           json_extract_string(field, '/kind of utilization tested') AS usage,
           json_extract_string(cited, '/doi~1url') AS reference_doi
    FROM data
), verified AS (
    SELECT *, (
        len(matched) = 1 AND len(hit.position) = 3
        AND hit.position[1] >= 0 AND hit.position[2] >= 0 AND hit.position[3] >= 0
        AND json_keys(doc, '/Physiology and metabolism')[hit.position[1] + 1] = 'metabolite utilization'
        AND json_keys(field)[hit.position[3] + 1] = 'utilization activity'
        AND regexp_full_match(hit.item, '/[0-9]+/Reference/[0-9]+')
        AND physical_id = occurrence_id AND physical_sha = row_sha256 AND sha256(decode(source_row)) = row_sha256
        AND len(cols) = 30 AND cols[5] = 'infores:bacdive' AND sha256(cols[22]) = complete_cell_sha256
        AND list_contains(string_split(lower(cols[22]), '|'), 'doi:' || doi)
        AND subject = 'kgmicrobe.strain:bacdive_' || strain
        AND object = 'CHEBI:' || json_extract_string(field, '/Chebi-ID')
        AND json_extract_string(field, '/@ref') = hit.ref AND json_extract_string(cited, '/@id') = hit.ref
        AND lower(reference_doi) = doi AND len(substrate) > 0 AND len(activity) > 0 AND len(usage) > 0
        AND len(subject_label) > 0 AND len(predicate_label) > 0 AND len(object_label) > 0
    ) AS valid
    FROM measured
), totals AS (
    SELECT count(*) AS rows, count(DISTINCT ordinal) AS ordinals, count(DISTINCT occurrence_id) AS ids,
           count(*) FILTER (WHERE valid IS TRUE) AS matches FROM verified
), population AS (
    SELECT count(*) AS control_rows, max(n) AS n,
           count(*) FILTER (WHERE typeof(n) IN ('INTEGER', 'BIGINT') AND n > 0) AS positive_integers
    FROM expected
)
SELECT ordinal, occurrence_id, row_sha256, subject, subject_label, predicate, predicate_label, object,
       object_label, cols[5] AS primary_knowledge_source, cols[22] AS release_publications,
       '/' || idx::VARCHAR || field_path AS raw_field_pointer, substrate AS native_substrate,
       usage AS native_usage, activity AS native_activity, hit.item AS numbered_item_pointer,
       hit.ref AS reference_id, reference_doi, json_extract_string(cited, '/pubmed') AS reference_pmid,
       producer_lines AS admitted_producer_lines
FROM totals CROSS JOIN population LEFT JOIN verified ON true
WHERE CASE WHEN control_rows = 1 AND positive_integers = 1 AND rows = n AND ordinals = n AND ids = n AND matches = n
           THEN true ELSE error('Physical identity, source field, reference, labels or population differ') END
ORDER BY ordinal;
