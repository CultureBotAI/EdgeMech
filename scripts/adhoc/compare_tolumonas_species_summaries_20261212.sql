-- EdgeMech #321, 2026-12-12. Compare strain observations to two species-summary views.
-- Supply native_observations from compare_bacdive_substrate_observations (TSV), expected_native
-- (one positive integer n), and species_summaries(view_name, physical_line, doc JSON) from
-- the numbered GTDB/NCBI species JSONL records for exactly the species under comparison.
-- Each output row describes one native field and one summary position, or an explicit miss
-- for that species/view. Compare the complete unmodified label, including substrate spelling.
WITH views(view_name) AS (VALUES ('GTDB'), ('NCBI')),
records AS (
    SELECT view_name, physical_line, doc, json_extract_string(doc, '$.tax_name') AS species
    FROM species_summaries
),
needed AS (SELECT DISTINCT n.species, v.view_name FROM native_observations n CROSS JOIN views v),
entries AS (
    SELECT r.species, r.view_name, r.physical_line, idx AS summary_index,
           json_extract(r.doc, '/summaries/' || idx::VARCHAR) AS item
    FROM records r,
         UNNEST(range(0, json_array_length(r.doc, '$.summaries')::BIGINT)) AS indices(idx)
),
items AS (
    SELECT *, json_extract_string(item, '$.name') AS label,
           json_extract_string(item, '$.majority_label') AS majority,
           json_extract(item, '$.percentages') AS percentages
    FROM entries
),
reported AS (
    SELECT *,
           regexp_extract(majority, '^(true|false): \(([0-9]+(?:\.[0-9]+)?)%\)$', 1) AS vote,
           try_cast(regexp_extract(majority, '^(true|false): \(([0-9]+(?:\.[0-9]+)?)%\)$', 2)
                    AS DOUBLE) AS reported_percent
    FROM items
),
signed AS (
    SELECT *, CASE
        WHEN json_type(item, '$.is_discrete') = 'BOOLEAN'
         AND json_extract_string(item, '$.is_discrete') = 'true'
         AND reported_percent > 50 AND reported_percent <= 100
         AND CASE vote WHEN 'true' THEN json_type(percentages, '$.true')
                       WHEN 'false' THEN json_type(percentages, '$.false')
             END IN ('BIGINT', 'UBIGINT', 'DOUBLE')
         AND reported_percent = CASE vote
             WHEN 'true' THEN try_cast(json_extract_string(percentages, '$.true') AS DOUBLE)
             WHEN 'false' THEN try_cast(json_extract_string(percentages, '$.false') AS DOUBLE)
         END THEN CASE vote WHEN 'true' THEN '+' WHEN 'false' THEN '-' END
    END AS summary_sign
    FROM reported
),
measurements AS (
    SELECT n.bacdive_id, n.species, n.designation, n.type_strain, n.culture_collection,
           n.field_pointer, n.condition, n.substrate, n.activity, n.chebi_raw,
           n.reference_ids, n.status AS release_status,
           CAST(json_extract(n.release_witnesses, '$[*].ordinal') AS VARCHAR) AS release_ordinals,
           r.view_name, r.physical_line AS species_line, i.summary_index, i.label AS summary_label,
           i.majority, i.percentages,
           try_cast(json_extract_string(i.item, '$.num_observations') AS BIGINT) AS observations,
           try_cast(json_extract_string(i.item, '$.unique_databases') AS BIGINT) AS databases,
           i.summary_sign,
           n.record_index::BIGINT AS record_index, n.field_index::BIGINT AS field_index
    FROM native_observations n JOIN records r USING (species)
    LEFT JOIN signed i ON i.species = n.species AND i.view_name = r.view_name
                     AND i.label = n.condition || ': ' || n.substrate
),
controls AS (
    SELECT (SELECT count(*) = 1 AND bool_and(n > 0 AND typeof(n) IN (
                   'TINYINT', 'SMALLINT', 'INTEGER', 'BIGINT', 'HUGEINT',
                   'UTINYINT', 'USMALLINT', 'UINTEGER', 'UBIGINT', 'UHUGEINT'
               )) FROM expected_native)
       AND (SELECT count(*) FROM native_observations) = (SELECT max(n) FROM expected_native)
       AND (SELECT count(DISTINCT field_pointer) = count(*) FROM native_observations)
       AND NOT EXISTS (SELECT 1 FROM native_observations WHERE nullif(condition, '') IS NULL
                       OR nullif(substrate, '') IS NULL OR nullif(species, '') IS NULL)
       AND NOT EXISTS (SELECT species, view_name FROM needed EXCEPT SELECT species, view_name FROM records)
       AND NOT EXISTS (SELECT species, view_name FROM records EXCEPT SELECT species, view_name FROM needed)
       AND (SELECT count(*) = count(DISTINCT (species, view_name)) AND
                   count(*) = count(DISTINCT (physical_line, view_name)) FROM records)
       AND NOT EXISTS (SELECT 1 FROM records WHERE physical_line IS NULL OR physical_line < 1
                       OR json_type(doc, '$.summaries') IS DISTINCT FROM 'ARRAY'
                       OR json_array_length(doc, '$.summaries') = 0)
       AND NOT EXISTS (SELECT 1 FROM items WHERE json_type(item, '$.name') IS DISTINCT FROM 'VARCHAR'
                       OR label = '') AS valid
)
SELECT m.* EXCLUDE(record_index, field_index),
       CASE WHEN summary_index IS NULL THEN 'no_exact_label'
            WHEN summary_sign IS NULL OR activity IS NULL OR activity NOT IN ('+', '-')
                 THEN 'undetermined_sign'
            WHEN activity = summary_sign THEN 'same_sign' ELSE 'opposite_sign' END AS comparison
FROM controls LEFT JOIN measurements m ON true
WHERE CASE WHEN valid THEN true ELSE error('Invalid native count, field, species view or summary') END
ORDER BY record_index, field_index, view_name, summary_index;
