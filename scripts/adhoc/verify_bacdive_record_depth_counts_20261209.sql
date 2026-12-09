-- Check EdgeMech BacDive depth counts with SQL grouping, 2026-12-09.
-- Inputs are the raw catalogue's two-role left join (CSV), #316 locator Parquet
-- and one canary ordinal or NULL for all. Output is a private aggregate by class.
WITH input_links AS (
    SELECT DISTINCT row_number, bacdive_id
    FROM source_bridge CROSS JOIN selection
    WHERE selection.ordinal IS NULL OR row_number = selection.ordinal
), flags AS (
    SELECT bacdive_id,
           bit_or(CASE
             WHEN normalized_doi IS NULL THEN 0
             WHEN normalized_doi = '10.1099/ijsem.0.004332' THEN 1
             WHEN regexp_full_match(normalized_doi, '10[.]60712/si-id[0-9]+[.][0-9]+') THEN 2
             ELSE 4 END) AS mask
    FROM source_keys
    GROUP BY bacdive_id
), projection AS (
    SELECT 'raw' AS population, mask FROM flags CROSS JOIN selection
    WHERE selection.ordinal IS NULL OR bacdive_id IN (SELECT bacdive_id FROM input_links)
    UNION ALL
    SELECT 'occurrences', bit_or(f.mask)
    FROM input_links l LEFT JOIN flags f USING (bacdive_id) GROUP BY l.row_number
), categories AS (
    SELECT population, CASE
             WHEN mask IS NULL THEN 'no_linked_raw_record'
             WHEN mask = 0 THEN 'no_typed_key'
             WHEN mask = 1 THEN 'lpsn_only'
             WHEN mask = 2 THEN 'straininfo_only'
             WHEN mask = 3 THEN 'lpsn_and_straininfo_only'
             ELSE 'at_least_one_other_key' END AS class
    FROM projection
)
SELECT population, class, count(*) AS count
FROM categories GROUP BY population, class ORDER BY population, class;
