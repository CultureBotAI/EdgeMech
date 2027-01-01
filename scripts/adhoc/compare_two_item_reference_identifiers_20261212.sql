-- EdgeMech #321, 2026-12-12. Compare the complete bibliographic items on
-- originals with two compatible numbered references in the frozen owner table.
-- Define the two session views below for the enrolled owner JSONL.gz and raw array.
-- Run pilot.jsonl.gz first, verify its row, then repeat with full.jsonl.gz.
-- Example: duckdb -csv -bail \
--   -cmd "CREATE TEMP VIEW owners AS SELECT * FROM read_ndjson_auto('pilot.jsonl.gz')" \
--   -cmd "CREATE TEMP VIEW native AS SELECT json FROM read_json_objects('bacdive_strains.json',format='array')" \
--   < this-file.sql > pilot.csv
-- This is a read-only query. Verify the two source hashes before each run.
SET threads = 1;

WITH originals AS (
    SELECT ordinal, doi, matched
    FROM owners
    WHERE len(matched) > 1
), numbered AS (
    SELECT DISTINCT ordinal, doi, ref.item AS item, ref.ref AS number
    FROM originals, unnest(matched) AS u(ref)
), paired AS (
    SELECT ordinal, doi, list(struct_pack(item := item, number := number) ORDER BY item) AS pair
    FROM numbered
    GROUP BY ordinal, doi
    HAVING count(DISTINCT item) = 2
), pairs AS (
    SELECT doi, pair, list(ordinal ORDER BY ordinal) AS ordinals
    FROM paired
    GROUP BY doi, pair
), records AS (
    -- With one scan thread, the raw array index follows the input order.
    SELECT row_number() OVER () - 1 AS idx, json AS doc
    FROM native
), items AS (
    SELECT pairs.*, idx,
           json_extract(doc, regexp_replace(pair[1].item, '^/[0-9]+', '')) AS a,
           json_extract(doc, regexp_replace(pair[2].item, '^/[0-9]+', '')) AS b
    FROM pairs LEFT JOIN records
        ON idx = cast(split_part(pair[1].item, '/', 2) AS BIGINT)
       AND idx = cast(split_part(pair[2].item, '/', 2) AS BIGINT)
)
SELECT ordinals, doi, idx AS record_index,
       pair[1].item AS item_a, pair[2].item AS item_b,
       json_extract_string(a, '/@id') AS id_a, json_extract_string(b, '/@id') AS id_b,
       json_extract_string(a, '/doi~1url') AS native_doi_a, json_extract_string(b, '/doi~1url') AS native_doi_b,
       json_extract_string(a, '/pubmed') AS native_pmid_a, json_extract_string(b, '/pubmed') AS native_pmid_b,
       json_extract_string(a, '/ID_cross_reference') AS cross_reference_a,
       json_extract_string(b, '/ID_cross_reference') AS cross_reference_b,
       list_sort(list_distinct(list_concat(json_keys(a), json_keys(b)))) AS native_fields,
       ARRAY(SELECT k FROM unnest(list_distinct(list_concat(json_keys(a), json_keys(b)))) AS keys(k)
             WHERE list_contains(json_keys(a), k) <> list_contains(json_keys(b), k)
                OR json_extract(a, concat('/', replace(replace(k, '~', '~0'), '/', '~1')))
                   IS DISTINCT FROM
                   json_extract(b, concat('/', replace(replace(k, '~', '~0'), '/', '~1')))
             ORDER BY k) AS unequal_fields,
       CASE WHEN len(pair) = 2 AND a IS NOT NULL AND b IS NOT NULL
                      AND json_extract_string(a, '/@id') = pair[1].number
                      AND json_extract_string(b, '/@id') = pair[2].number
            THEN true ELSE error('Released reference pointers or numbers differ from raw items') END
           AS references_verified
FROM items
ORDER BY idx, item_a, item_b, doi;
