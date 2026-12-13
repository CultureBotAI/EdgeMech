-- EdgeMech BacDive bibliographic coverage, 2026-12-13.
-- Set positions_path, bridge_path, eligibility_path and census_path before .read.
-- Set target_pmid for a one-work pilot. By default, emit one row per unassigned PMID.
-- The census TSV is headerless: ordinal, occurrence ID, release-row SHA-256, review role.
-- Counts measure record-level context on eligible release originals.

CREATE TEMP TABLE scope_check AS
SELECT CASE WHEN count(*) = 1 AND count(*) FILTER (WHERE s.bridge_sha256 = sha256(b.content)
                 AND s.graph_occurrences.excluded.any_explicit_locator = 0) = 1
            THEN true ELSE error('The eligibility certificate does not cover this physical bridge') END AS passed
FROM read_json_auto(getvariable('eligibility_path')) s
CROSS JOIN read_blob(getvariable('bridge_path')) b;

CREATE TEMP TABLE unresolved AS
SELECT bacdive_id::BIGINT AS bacdive_id, pointer, pmid
FROM read_csv(getvariable('positions_path'), delim='\t', header=true, all_varchar=true)
WHERE series = 'pmid_item' AND doi IS NULL
  AND (getvariable('target_pmid') IS NULL OR pmid = getvariable('target_pmid')::VARCHAR);

CREATE TEMP TABLE item_check AS
SELECT CASE WHEN count(*) = count(DISTINCT pointer)
                 AND count(*) = count(bacdive_id)
                 AND count(*) = count(*) FILTER (WHERE regexp_full_match(pmid, '[1-9][0-9]*'))
                 AND (getvariable('target_pmid') IS NULL OR count(*) > 0)
            THEN true ELSE error('Invalid native position identity or absent pilot PMID') END AS passed
FROM unresolved;

CREATE TEMP TABLE census AS
SELECT * FROM read_csv(getvariable('census_path'), delim='\t', header=false,
    columns={'ordinal':'BIGINT', 'urn':'VARCHAR', 'row_hash':'VARCHAR', 'review_role':'VARCHAR'});
CREATE TEMP TABLE census_check AS
SELECT CASE WHEN count(*) = count(DISTINCT ordinal) AND count(*) = count(DISTINCT urn)
                 AND count(*) = count(*) FILTER (WHERE ordinal >= 0
                     AND regexp_full_match(urn, 'urn:kg-microbe:occurrence:v1:[a-f0-9]{64}')
                     AND regexp_full_match(row_hash, '[a-f0-9]{64}'))
            THEN true ELSE error('Duplicate or invalid census identity') END AS passed
FROM census;

-- A single original can name its strain in both an endpoint and publications.
CREATE TEMP TABLE physical AS
SELECT DISTINCT b.bacdive_id, b.row_number AS ordinal, b.occurrence_id
FROM read_parquet(getvariable('bridge_path')) b
JOIN (SELECT DISTINCT bacdive_id FROM unresolved) r USING (bacdive_id);

CREATE TEMP TABLE physical_check AS
SELECT CASE WHEN count(*) = count(DISTINCT p.ordinal)
                 AND count(*) = count(DISTINCT p.occurrence_id)
                 AND count(*) FILTER (WHERE c.ordinal IS NOT NULL AND c.urn IS DISTINCT FROM p.occurrence_id) = 0
                 AND NOT EXISTS (SELECT 1 FROM physical p2 JOIN census c2 ON c2.urn = p2.occurrence_id
                                 WHERE c2.ordinal <> p2.ordinal)
            THEN true ELSE error('Ambiguous physical record or census occurrence mismatch') END AS passed
FROM physical p LEFT JOIN census c USING (ordinal);

-- Group native positions before joining physical rows. A repeated bibliography
-- item on the same strain must not multiply the eligible-original count.
WITH record_items AS (
    SELECT pmid, bacdive_id, count(*) AS items
    FROM unresolved GROUP BY pmid, bacdive_id
), record_counts AS (
    SELECT p.bacdive_id, count(*) AS eligible, count(c.ordinal) AS documented,
           min(p.ordinal) AS first_ordinal, min(p.ordinal) FILTER (WHERE c.ordinal IS NULL) AS first_outside
    FROM physical p LEFT JOIN census c USING (ordinal) GROUP BY p.bacdive_id
)
SELECT i.pmid, sum(i.items)::BIGINT AS native_positions,
       count(*) AS raw_records, count(*) FILTER (WHERE r.eligible IS NULL) AS records_without_locator,
       coalesce(sum(r.eligible), 0)::BIGINT AS eligible_originals,
       coalesce(sum(r.documented), 0)::BIGINT AS documented_originals,
       coalesce(sum(r.eligible - r.documented), 0)::BIGINT AS outside_census,
       min(r.first_ordinal) AS first_ordinal, min(r.first_outside) AS first_outside_ordinal
FROM record_items i LEFT JOIN record_counts r USING (bacdive_id)
GROUP BY i.pmid ORDER BY eligible_originals DESC, i.pmid::BIGINT;
