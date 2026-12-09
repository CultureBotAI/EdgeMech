-- Independently reopen #345 JSONL and compare every saved pair and owner path, 2026-12-09.
-- Set DuckDB variables source_file, pair_file and selected_ordinal (NULL for full).
-- Only aggregate counts and SHA-256 digests leave this query.
SET threads = 1;
SET memory_limit = '512MiB';
CREATE TEMP TABLE input_bytes AS SELECT content FROM read_blob(getvariable('source_file'));
SELECT CASE WHEN sha256(content) != 'a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514'
            THEN error('wrong #345 occurrence input') ELSE 'verified' END AS input_hash
FROM input_bytes;
CREATE TEMP TABLE cohort AS
SELECT line::JSON AS r FROM
  (SELECT unnest(string_split(decode(content), chr(10))) AS line FROM input_bytes)
WHERE line <> '';
CREATE TEMP VIEW selected AS SELECT * FROM cohort WHERE getvariable('selected_ordinal') IS NULL
  OR (r->>'row_number')::BIGINT = getvariable('selected_ordinal');
CREATE TEMP TABLE saved AS SELECT json AS r FROM read_ndjson_objects(getvariable('pair_file'));

-- JSON values retain original integer/string reference IDs, array indices and token spans.
CREATE TEMP MACRO row_identity(r) AS json_array(r->'row_number', r->'occurrence_id', r->'row_sha256',
  r->'bacdive_id', r->'raw_record_indices', r->'producer_projection_sha256', r->'producer_rows');
CREATE TEMP TABLE expected AS
SELECT row_identity(r) AS identity, token.value->>'normalized_doi' AS doi,
  json_array(f.value->'field_pointer', f.value->'owner_pointer', link.value->'ref_pointer',
    link.value->'raw_reference_id', entry.value->'reference_id', entry.value->'raw_reference_id',
    entry.value->'reference_pointer', token.value->'role', token.value->'pointer',
    token.value->'raw_token', token.value->'start_char', token.value->'end_char') AS path
FROM selected, json_each(r, '$.matching_field_observations') f,
  json_each(f.value, '$.reference_links') link, json_each(link.value, '$.entries') entry,
  json_each(entry.value, '$.doi_occurrences') token
WHERE r->>'disposition' = 'shape_field_with_linked_bibliographic_doi'
  AND link.value->>'resolution' = 'unique'
  AND token.value->>'role' IN ('bibliography_doi', 'reference_doi');
CREATE TEMP TABLE emitted AS
SELECT row_identity(r) AS identity, r->>'normalized_doi' AS doi,
  json_array(p.value->'field_pointer', p.value->'owner_pointer', p.value->'ref_pointer',
    p.value->'field_raw_reference_id', p.value->'reference_id', p.value->'entry_raw_reference_id',
    p.value->'reference_pointer', p.value->'role', p.value->'pointer',
    p.value->'raw_token', p.value->'start_char', p.value->'end_char') AS path
FROM saved, json_each(r, '$.source_paths') p
WHERE p.value->>'normalized_doi' = r->>'normalized_doi';
CREATE TEMP TABLE expected_pairs AS SELECT DISTINCT identity, doi FROM expected;
WITH missing AS (FROM expected EXCEPT ALL FROM emitted),
extra AS (FROM emitted EXCEPT ALL FROM expected),
saved_pairs AS (SELECT row_identity(r) AS identity, r->>'normalized_doi' AS doi FROM saved),
missing_pairs AS (FROM expected_pairs EXCEPT ALL FROM saved_pairs),
extra_pairs AS (FROM saved_pairs EXCEPT ALL FROM expected_pairs),
bad_tokens AS (SELECT 1 FROM saved, json_each(r, '$.source_paths') p
               WHERE (p.value->>'normalized_doi') IS DISTINCT FROM (r->>'normalized_doi'))
SELECT CASE WHEN EXISTS (FROM missing) OR EXISTS (FROM extra) OR EXISTS (FROM missing_pairs)
    OR EXISTS (FROM extra_pairs) OR EXISTS (FROM bad_tokens)
  THEN error('saved pairs or owner/reference/token path multiset differs') ELSE 'verified' END AS readback;
WITH per_doi AS (SELECT doi, count(*) AS n FROM expected_pairs GROUP BY doi),
per_occurrence AS (SELECT row_identity(r) AS identity, count(doi) AS n FROM selected
                   LEFT JOIN expected_pairs ON row_identity(r) = expected_pairs.identity GROUP BY 1)
SELECT (SELECT count(*) FROM cohort) AS cohort_size,
  (SELECT count(*) FROM selected) AS selected_occurrences,
  (SELECT count(*) FROM per_occurrence WHERE n > 0) AS occurrences_with_doi,
  (SELECT count(*) FROM per_occurrence WHERE n>1) AS multiple_doi_occurrences,
  (SELECT histogram(n) FROM per_occurrence) AS dois_per_occurrence,
  (SELECT count(*) FROM expected_pairs) AS distinct_pairs,
  (SELECT count(*) FROM expected) AS source_paths, count(*) AS distinct_dois,
  coalesce(sum(n) FILTER (WHERE n > 1), 0) AS assignments_on_shared_dois,
  coalesce(sum(n-1), 0) AS repeat_assignments, coalesce(histogram(n), map()) AS occurrences_per_doi
FROM per_doi;
