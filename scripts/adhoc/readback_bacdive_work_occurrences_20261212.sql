-- Verify the dated per-work index against the frozen physical bridge and literal mentions.
-- Run from the private doi-and-scope root. Output is one metadata-only control row.
-- EdgeMech BacDive work occurrence index, 2026-12-12.
SET threads = 2;
SET memory_limit = '768MB';
WITH population AS (
    SELECT bacdive_id, count(DISTINCT row_number) AS physical
    FROM read_parquet('bridge-full/locators.parquet')
    GROUP BY bacdive_id
), literal_records AS (
    SELECT DISTINCT normalized_doi AS doi, bacdive_id, role
    FROM read_parquet('all-bacdive-doi-locators/full/mentions.parquet')
), expected AS (
    SELECT doi, sum(physical) FILTER (WHERE role = 'reference_doi') AS numbered,
           sum(physical) FILTER (WHERE role = 'bibliography_doi') AS bibliography
    FROM literal_records JOIN population USING (bacdive_id)
    GROUP BY doi
), saved AS (
    SELECT * FROM read_csv('bacdive-work-occurrence-index-20261212/full/works.tsv.gz',
                          header=true, delim='\t')
)
SELECT count(*) AS compared_keys, count(expected.doi) AS literal_keys,
       count(*) FILTER (WHERE saved.doi IS NULL
                  OR saved.reference_doi IS DISTINCT FROM coalesce(numbered, 0)
                  OR saved.bibliography_doi IS DISTINCT FROM coalesce(bibliography, 0))
           AS mismatches,
       sum(eligible_originals) AS work_original_pairs,
       count(*) FILTER (WHERE first_outside_ordinal IS NULL) AS without_outside_cursor
FROM expected FULL OUTER JOIN saved USING (doi);
