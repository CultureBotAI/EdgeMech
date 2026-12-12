-- EdgeMech coverage, 2026-12-12. Run from the private output directory.
-- Input: items.tsv from trace_bibliography_field_context_20261212.py.
-- Output: field, source-record and physical-original counts by DOI attribution.
-- Counts for different item classes can refer to the same original.
WITH source AS MATERIALIZED (
    SELECT * FROM read_csv('items.tsv', delim = '\t', header = true, all_varchar = true)
), proof AS (
    -- Bind the aggregate to the independently replayed multiset, allowing a change in row order.
    SELECT sha256(string_agg(row_hash, '' ORDER BY row_hash)) AS digest
    FROM (SELECT sha256(CAST(to_json(source) AS VARCHAR)) AS row_hash FROM source) AS hashes
), items AS (
    SELECT *, CASE WHEN v10_attributed_doi IS NULL THEN 'unassigned'
                   ELSE 'attributed' END AS attribution
    FROM source
)
SELECT CASE WHEN (SELECT digest FROM proof) IS DISTINCT FROM
                     '0de7f1a670ee946930df05514b96f728221a15cbc9f248317ad2cf3873260a94'
            THEN error('Expected the complete dated bibliography context export')
            ELSE coalesce(attribution, 'all') END AS doi_attribution,
       count(DISTINCT item_pointer) AS item_positions,
       count(DISTINCT bid) AS bacdive_records,
       count(DISTINCT pmid) AS pmids,
       count(DISTINCT v10_attributed_doi) AS attributed_dois,
       count(ordinal) AS item_original_pairs,
       count(DISTINCT ordinal) AS originals,
       count(DISTINCT item_pointer) FILTER (WHERE ordinal IS NULL) AS unlinked_items,
       count(ordinal) FILTER (WHERE census_role IS NOT NULL) AS census_item_original_pairs,
       count(DISTINCT ordinal) FILTER (WHERE census_role IS NOT NULL) AS census_originals,
       count(ordinal) FILTER (WHERE matching_documented_direct_literal = '1') AS same_direct_pairs
FROM items
GROUP BY GROUPING SETS ((), (attribution))
ORDER BY doi_attribution;
