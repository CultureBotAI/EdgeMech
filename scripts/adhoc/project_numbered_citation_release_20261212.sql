-- Reopen the numbered reference and released citation for a selected DOI.
-- EdgeMech #321, 2026-12-12. Input views: owner_rows(json) from the selected
-- publication-owner JSONL, inventory from the corresponding release partitions,
-- parameters(doi, item_pointer, reference_id, expected_originals), and
-- native_item(item_pointer, item) from the independently opened numbered JSON object.
-- Output: the projection accepted by verify_release_predicate_rows_20261212.py,
-- plus the source item, PMID, candidate-position status and number of positions.
-- A pilot supplies one original through these same four views before the full run.

WITH parameters_checked AS (
    SELECT CASE WHEN count(*) = 1
                     AND regexp_full_match(typeof(first(p.expected_originals)), 'U?(TINYINT|SMALLINT|INTEGER|BIGINT|HUGEINT)')
                     AND try_cast(first(p.expected_originals) AS BIGINT) > 0
                THEN first(p) ELSE error('Expected one positive integer count in one parameter row') END AS p
    FROM parameters p
), native_checked AS (
    SELECT CASE WHEN count(*) = 1 THEN first(item) ELSE error('Expected one numbered item') END AS item,
           first(item_pointer) AS item_pointer
    FROM native_item
), owners AS (
    SELECT CASE WHEN json_type(json, '$.ordinal') = 'UBIGINT' AND (json ->> 'ordinal')::UBIGINT > 0
                THEN (json ->> 'ordinal')::BIGINT ELSE error('Expected a positive integer ordinal') END AS ordinal,
           json ->> 'occurrence_id' AS occurrence_id,
           json ->> 'row_sha256' AS row_sha256,
           json ->> 'doi' AS doi,
           json ->> 'complete_cell_sha256' AS cell_sha256,
           json -> 'candidates' AS candidates,
           json ->> 'map_status' AS map_status,
           json -> 'matched' AS matched,
           json -> 'producer_lines' AS producer_lines
    FROM owner_rows
), positions AS (
    SELECT o.*, i.primary_knowledge_source, i.subject, i.predicate, i.object,
           i.publications, n.item ->> 'pubmed' AS native_pmid, p.item_pointer,
           (json_type(n.item, '$.pubmed') IS NULL OR json_type(n.item, '$.pubmed') = 'NULL'
            OR (json_type(n.item, '$.pubmed') IN ('UBIGINT', 'VARCHAR')
                AND regexp_full_match(n.item ->> 'pubmed', '[1-9][0-9]*'))) AS valid_pmid,
           list_contains(string_split(i.publications, '|'), 'doi:' || p.doi) AS carries_doi,
           checks.*,
           (o.doi = p.doi AND n.item_pointer = p.item_pointer
            AND regexp_full_match(p.doi, '10\.[0-9]{4,9}/[^\s|\x00-\x1f\x7f]+')
            AND NOT starts_with(p.doi, '10.13145/bacdive')
            AND json_type(n.item, '$."doi/url"') = 'VARCHAR'
            AND lower(regexp_replace(
                      regexp_replace(n.item ->> '$."doi/url"', '^\s+|\s+$', '', 'g'),
                      '^(doi:|https?://(dx\.)?doi\.org/)', '', 'i')) = p.doi
            AND (n.item ->> '@id') = p.reference_id) AS same_reference
    FROM owners AS o
    CROSS JOIN (SELECT unnest(p) FROM parameters_checked) AS p
    CROSS JOIN native_checked AS n
    CROSS JOIN LATERAL (
        SELECT count(*) AS matched_count,
               count(DISTINCT try_cast(pos AS BIGINT[3])) AS distinct_positions,
               bool_and(coalesce((hit ->> 'item') = p.item_pointer
                   AND (hit ->> 'ref') = p.reference_id
                   AND json_type(pos) = 'ARRAY' AND json_array_length(pos) = 3
                   AND json_type(pos, '$[0]') = 'UBIGINT'
                   -- Singleton native blocks have a null list index.
                   AND json_type(pos, '$[1]') IN ('UBIGINT', 'NULL')
                   AND json_type(pos, '$[2]') = 'UBIGINT', false)) AS same_numbered_item
        FROM (SELECT hit, hit -> 'position' AS pos
              FROM (SELECT json_extract(o.matched, k) AS hit
                    FROM unnest(range(json_array_length(o.matched)::BIGINT)) AS t(k)) AS items) AS hits
    ) AS checks
    LEFT JOIN inventory AS i
      ON i.row_number = o.ordinal AND i.occurrence_id = o.occurrence_id
     AND i.row_sha256 = o.row_sha256
), guard AS (
    SELECT CASE WHEN count(*) = (SELECT p.expected_originals FROM parameters_checked)
                     AND count(*) > 0 AND count(*) = count(DISTINCT ordinal)
                     AND bool_and(coalesce(
                         primary_knowledge_source = 'infores:bacdive' AND carries_doi
                         AND sha256(publications) = cell_sha256
                         AND valid_pmid AND same_reference AND same_numbered_item
                         AND distinct_positions = matched_count
                         AND json_type(candidates) = 'UBIGINT'
                         AND candidates::BIGINT >= matched_count
                         AND map_status = CASE WHEN candidates::BIGINT = 1 THEN 'matched_unique_position'
                                 WHEN candidates::BIGINT = matched_count THEN 'matched_all_alternative_positions'
                                 ELSE 'matched_some_alternative_positions' END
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
