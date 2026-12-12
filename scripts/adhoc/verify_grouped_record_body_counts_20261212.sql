-- Independent aggregate check for the Task160 grouped-record holdings comparison, 2026-12-12.
-- Run from doi-and-scope-20261209 against the verified occurrence index and midnight reports.
-- SQL=/absolute/path/to/scripts/adhoc/verify_grouped_record_body_counts_20261212.sql
-- duckdb -bail -csv -cmd "CREATE TEMP VIEW run_scope AS SELECT 'pilot' AS cohort" < "$SQL" > pilot.csv
-- Inspect the persisted six rows for BacDive 2354 before running full in the same directory:
-- duckdb -bail -csv -cmd "CREATE TEMP VIEW run_scope AS SELECT 'full' AS cohort" < "$SQL" > full.csv
-- Each eligible original belongs to at most one BacDive record in the frozen bridge.
-- Each case is counted once per host and database-paper choice regardless of its citation count.
SET threads = 2;

CREATE TEMP TABLE source_reports AS
WITH expected(host, digest) AS (VALUES
    ('m1', '9d0911410594a76d958fee1c10dfe6a0250590b8c07fd5bb87318fbe08251230'),
    ('m5', '50bdc07336ba684b0d36f1fd3093347befce698b18892ed0eb616b04916cf262')
), files AS (
    SELECT filename, sha256(content) AS digest, content::JSON AS document
    FROM read_text(['library-bacdive-availability-0000-20261212/m1-full.json',
                    'library-bacdive-availability-0000-20261212/m5-full.json'])
)
SELECT e.host, CASE WHEN f.digest = e.digest AND (f.document ->> 'host') = e.host
        AND (f.document ->> 'selected_roster_keys')::INTEGER = 84671
        THEN from_json(f.document -> 'objects',
                       '[{"matching_dois":["VARCHAR"],"state":"VARCHAR","kind":"VARCHAR"}]')
        ELSE error('Incomplete or misidentified native host snapshot: ' || e.host) END AS objects
FROM expected e LEFT JOIN files f
    ON f.filename = 'library-bacdive-availability-0000-20261212/' || e.host || '-full.json';

CREATE TEMP TABLE cited AS
SELECT doi, bacdive_id, eligible_originals
FROM read_csv('bacdive-work-occurrence-index-20261212/verified/work-records.tsv.gz',
              delim='\t', header=true)
WHERE CASE (SELECT cohort FROM run_scope) WHEN 'pilot' THEN bacdive_id = 2354 WHEN 'full' THEN true
          ELSE error('Set cohort to pilot or full') END;

CREATE TEMP TABLE census_records AS
SELECT b.bacdive_id, count(DISTINCT b.row_number) AS documented
FROM read_parquet('bridge-full/locators.parquet') b
JOIN read_csv('task160-census-276-20261212/handoff/exact-767.tsv', header=false, delim='\t',
              columns={'ordinal':'BIGINT','occurrence':'VARCHAR','row_sha':'VARCHAR','role':'VARCHAR'}) c
  ON b.row_number = c.ordinal AND b.occurrence_id = c.occurrence
WHERE (SELECT cohort FROM run_scope) = 'full' OR b.bacdive_id = 2354
GROUP BY b.bacdive_id;

WITH verified_dois AS (
    SELECT DISTINCT h.host, unnest(obj.matching_dois) AS doi
    FROM source_reports h, unnest(h.objects) AS objects(obj)
    WHERE obj.state = 'verified_local_bytes' AND obj.kind IN ('pdf', 'fulltext')
), host_keys AS (
    SELECT host, doi FROM verified_dois
    UNION SELECT 'union', doi FROM verified_dois
), scenarios(host, omit_database_paper) AS (
    SELECT * FROM (VALUES ('m1'), ('m5'), ('union')) h, (VALUES (false), (true)) s
), matching AS (
    SELECT s.host, s.omit_database_paper, c.doi, c.bacdive_id, c.eligible_originals
    FROM scenarios s JOIN host_keys k USING (host) JOIN cited c USING (doi)
    WHERE NOT s.omit_database_paper OR c.doi <> '10.1099/ijsem.0.004332'
), per_record AS (
    SELECT host, omit_database_paper, bacdive_id,
           CASE WHEN min(eligible_originals) = max(eligible_originals) THEN min(eligible_originals)
                ELSE error('Inconsistent eligible count for one record') END AS eligible
    FROM matching GROUP BY host, omit_database_paper, bacdive_id
), key_counts AS (
    SELECT host, omit_database_paper, count(DISTINCT doi) AS matched_doi_keys
    FROM matching GROUP BY host, omit_database_paper
)
SELECT s.host, s.omit_database_paper, coalesce(k.matched_doi_keys, 0) AS matched_doi_keys,
       count(r.bacdive_id) AS bacdive_records, coalesce(sum(r.eligible), 0) AS eligible_originals,
       coalesce(sum(c.documented), 0) AS in_census767,
       coalesce(sum(r.eligible), 0) - coalesce(sum(c.documented), 0) AS outside_census767
FROM scenarios s LEFT JOIN key_counts k USING (host, omit_database_paper)
LEFT JOIN per_record r USING (host, omit_database_paper) LEFT JOIN census_records c USING (bacdive_id)
GROUP BY s.host, s.omit_database_paper, k.matched_doi_keys ORDER BY s.host, s.omit_database_paper;
