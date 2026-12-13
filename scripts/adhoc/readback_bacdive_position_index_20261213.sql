-- Compare the roster index with the complete typed positions and the physical bridge.
-- Set DuckDB variables positions_path, ledger_path, bridge_path, works_path and records_path to their local
-- paths first. Output counts duplicated or differing rows in either direction.
-- EdgeMech release-wide BacDive citation accounting, 2026-12-13.
SET threads = 2;
SET memory_limit = '768MB';

CREATE TEMP TABLE census AS
SELECT * FROM read_csv(getvariable('ledger_path'), delim='\t', header=false,
    columns={'ordinal':'BIGINT', 'urn':'VARCHAR', 'row_hash':'VARCHAR', 'role':'VARCHAR'});

SET VARIABLE census_size = (
    SELECT CASE WHEN count(*) > 0 AND count(*) = count(DISTINCT ordinal)
                  AND count(*) = count(DISTINCT urn)
                  AND count(*) = count(*) FILTER (WHERE ordinal >= 0
                      AND regexp_full_match(urn, 'urn:kg-microbe:occurrence:v1:[0-9a-f]{64}')
                      AND regexp_full_match(row_hash, '[0-9a-f]{64}'))
                THEN count(*) ELSE error('Invalid or duplicated physical census identity') END
    FROM census
);

CREATE TEMP TABLE saved_records AS
FROM read_csv(getvariable('records_path'), delim='\t', header=true);
CREATE TEMP TABLE saved_works AS
FROM read_csv(getvariable('works_path'), delim='\t', header=true);

-- Identical values at consecutive cutoffs are possible for cases outside the bridge.
-- Validate the ordered schema of the very tables used in the value comparison below.
SELECT CASE WHEN list(name ORDER BY cid) = [
    'doi', 'raw_record_index', 'bacdive_id', 'source_roles', 'eligible_originals',
    'in_census' || getvariable('census_size'), 'first_ordinal', 'first_outside_ordinal'
] THEN true ELSE error('Saved record header differs from the physical census') END
FROM pragma_table_info('saved_records');
SELECT CASE WHEN list(name ORDER BY cid) = [
    'doi', 'bacdive_records', 'eligible_originals', 'in_census' || getvariable('census_size'),
    'outside_census' || getvariable('census_size'), 'first_ordinal', 'first_outside_ordinal',
    'first_outside_bacdive_id', 'reference_doi', 'bibliography_doi', 'record_pmid_only_reference',
    'record_pmid_only_bibliography', 'record_numbered_title'
] THEN true ELSE error('Saved work header differs from the physical census') END
FROM pragma_table_info('saved_works');

CREATE TEMP TABLE native_roles AS
SELECT DISTINCT doi, raw_index, bacdive_id,
    CASE series
        WHEN 'literal' THEN source_role
        WHEN 'title_item' THEN 'record_numbered_title'
        WHEN 'pmid_item' THEN 'record_pmid_only_' || source_role
        ELSE error('Unrecognized position series')
    END AS role
FROM read_csv(getvariable('positions_path'), delim='\t', header=true)
WHERE doi IS NOT NULL;

CREATE TEMP TABLE population AS
SELECT l.bacdive_id, count(DISTINCT l.row_number) AS eligible,
       CASE WHEN count(*) FILTER (WHERE c.ordinal IS NOT NULL AND l.occurrence_id IS DISTINCT FROM c.urn) > 0
            THEN error('Census occurrence differs from the physical bridge')
            ELSE count(DISTINCT c.ordinal) END AS enrolled, min(l.row_number) AS first_n,
       min(l.row_number) FILTER (WHERE c.ordinal IS NULL) AS outside_n
FROM read_parquet(getvariable('bridge_path')) l LEFT JOIN census c ON l.row_number=c.ordinal
GROUP BY l.bacdive_id;

CREATE TEMP TABLE expected_records AS
SELECT n.doi, n.raw_index, n.bacdive_id, string_agg(n.role, '|' ORDER BY n.role) AS roles,
       p.eligible, p.enrolled, p.first_n, p.outside_n
FROM native_roles n LEFT JOIN population p USING (bacdive_id)
GROUP BY n.doi, n.raw_index, n.bacdive_id, p.eligible, p.enrolled, p.first_n, p.outside_n;

CREATE TEMP TABLE expected_works AS
WITH work_counts AS (
    SELECT doi, count(*) AS records, sum(eligible) AS eligible, sum(enrolled) AS enrolled,
           sum(eligible-enrolled) AS outside, min(first_n) AS first_n, min(outside_n) AS outside_n,
           arg_min(bacdive_id, outside_n) AS first_outside_record
    FROM expected_records GROUP BY doi
), role_counts AS (
    SELECT n.doi,
           sum(CASE WHEN role='reference_doi' THEN eligible ELSE 0 END) AS numbered,
           sum(CASE WHEN role='bibliography_doi' THEN eligible ELSE 0 END) AS bibliography,
           sum(CASE WHEN role='record_pmid_only_reference' THEN eligible ELSE 0 END) AS pmid_numbered,
           sum(CASE WHEN role='record_pmid_only_bibliography' THEN eligible ELSE 0 END) AS pmid_bibliography,
           sum(CASE WHEN role='record_numbered_title' THEN eligible ELSE 0 END) AS title
    FROM native_roles n JOIN population p USING (bacdive_id) GROUP BY n.doi
)
SELECT w.*, r.* EXCLUDE (doi) FROM work_counts w JOIN role_counts r USING (doi);

WITH missing_records AS (FROM expected_records EXCEPT ALL FROM saved_records),
extra_records AS (FROM saved_records EXCEPT ALL FROM expected_records),
missing_works AS (FROM expected_works EXCEPT ALL FROM saved_works),
extra_works AS (FROM saved_works EXCEPT ALL FROM expected_works)
SELECT (SELECT count(*) FROM expected_records) AS doi_record_pairs,
       (SELECT count(*) FROM expected_works) AS doi_keys,
       (SELECT count(*) FROM missing_records) AS missing_records,
       (SELECT count(*) FROM extra_records) AS extra_records,
       (SELECT count(*) FROM missing_works) AS missing_works,
       (SELECT count(*) FROM extra_works) AS extra_works;
