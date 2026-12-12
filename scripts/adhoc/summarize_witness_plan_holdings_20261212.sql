-- Count field and holdings outcomes in the Task208 joined TSV for #321 (2026-12-12).
-- Input variable: holdings_tsv. Output: one row per field-coverage category and a total.
WITH h AS (
    SELECT * FROM read_csv(getvariable('holdings_tsv'), delim = '\t', header = true,
        types = {'m1_bytes':'INTEGER', 'm5_bytes':'INTEGER',
                 'm1_body':'INTEGER', 'm5_body':'INTEGER'})
)
SELECT coalesce(field_coverage, 'all') AS field_coverage, count(*) AS doi_keys,
       count(m1_bytes) AS measured_keys,
       sum(m1_bytes) AS m1_bytes_keys, sum(m1_body) AS m1_body_keys,
       sum(m5_bytes) AS m5_bytes_keys, sum(m5_body) AS m5_body_keys,
       sum(greatest(m1_bytes,m5_bytes)) AS either_bytes_keys,
       sum(greatest(m1_body,m5_body)) AS either_body_keys
FROM h GROUP BY GROUPING SETS ((field_coverage), ()) ORDER BY field_coverage;
