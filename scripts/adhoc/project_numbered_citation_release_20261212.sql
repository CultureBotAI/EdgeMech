-- Reopen the numbered reference and released citation for a selected DOI.
-- EdgeMech #321, 2026-12-12. Input views: owner_rows(json) from the selected
-- publication-owner JSONL, inventory from the corresponding release partitions,
-- parameters(doi, item_pointer, reference_id, expected_originals), and
-- native_item(item_pointer, item) from the independently opened numbered JSON object.
-- Output: the projection accepted by verify_release_predicate_rows_20261212.py,
-- plus the source item, PMID, candidate-position status and number of positions.
-- A pilot supplies one original through these same four views before the full run.

WITH parameters_checked AS (
    SELECT CASE WHEN count(*) = 1 THEN first(p) ELSE error('Expected one parameter row') END AS p
    FROM parameters p
), native_checked AS (
    SELECT CASE WHEN count(*) = 1 THEN first(item) ELSE error('Expected one numbered item') END AS item,
           first(item_pointer) AS item_pointer
    FROM native_item
), owners AS (
    SELECT (json ->> 'ordinal')::BIGINT AS ordinal,
           json ->> 'occurrence_id' AS occurrence_id,
           json ->> 'row_sha256' AS row_sha256,
           json ->> 'doi' AS doi,
           json ->> 'map_status' AS map_status,
           json -> 'matched' AS matched,
           json -> 'producer_lines' AS producer_lines
    FROM owner_rows
), positions AS (
    SELECT o.*, i.primary_knowledge_source, i.subject, i.predicate, i.object,
           i.publications, n.item ->> 'pubmed' AS native_pmid, p.item_pointer,
           list_contains(string_split(i.publications, '|'), 'doi:' || p.doi) AS carries_doi,
           NOT EXISTS (
               SELECT 1 FROM unnest(range(json_array_length(o.matched)::BIGINT)) t(k)
               WHERE (json_extract(o.matched, k) ->> 'item') IS DISTINCT FROM p.item_pointer
                  OR (json_extract(o.matched, k) ->> 'ref') IS DISTINCT FROM p.reference_id
           ) AS same_numbered_item,
           (o.doi = p.doi AND n.item_pointer = p.item_pointer
            AND (n.item ->> '$."doi/url"') = p.doi
            AND (n.item ->> '@id') = p.reference_id) AS same_reference
    FROM owners AS o
    CROSS JOIN (SELECT unnest(p) FROM parameters_checked) AS p
    CROSS JOIN native_checked AS n
    LEFT JOIN inventory AS i
      ON i.row_number = o.ordinal AND i.occurrence_id = o.occurrence_id
     AND i.row_sha256 = o.row_sha256
), guard AS (
    SELECT CASE WHEN count(*) = (SELECT p.expected_originals FROM parameters_checked)
                     AND count(*) > 0 AND count(*) = count(DISTINCT ordinal)
                     AND bool_and(coalesce(
                         primary_knowledge_source = 'infores:bacdive' AND carries_doi
                         AND same_reference AND same_numbered_item
                         AND json_type(matched) = 'ARRAY' AND json_array_length(matched) > 0
                         AND json_type(producer_lines) = 'ARRAY' AND json_array_length(producer_lines) > 0,
                         false))
                THEN true ELSE error('Incomplete or conflicting numbered-reference projection') END AS ok
    FROM positions
)
SELECT ordinal, occurrence_id, row_sha256, subject, predicate, object, primary_knowledge_source,
       publications AS release_publications, producer_lines AS admitted_producer_lines,
       item_pointer, native_pmid, map_status, json_array_length(matched) AS matched_positions
FROM guard LEFT JOIN positions ON true
WHERE guard.ok
ORDER BY ordinal;
