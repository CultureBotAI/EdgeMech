-- Compare September and corrected LPSN API producer evidence, EdgeMech #656/#662, 2026-12-10.
-- LPSN_OLD and LPSN_NEW are the two producer edge TSVs. LPSN_PHASE is 'pilot' or 'full'.
-- Run the DuckDB CLI with -bail -json and this file on stdin. Output is one aggregate.
-- Both TSVs are parsed from the exact UTF-8 buffers whose SHA-256 digests are verified.
CREATE TEMP TABLE run_config AS
SELECT CASE WHEN getenv('LPSN_PHASE') IN ('pilot', 'full') THEN getenv('LPSN_PHASE')
            ELSE error('Choose pilot or full') END AS phase;

CREATE TEMP TABLE verified_edges AS
WITH inputs(stage, payload, expected_sha256) AS (
    SELECT 'old', CASE WHEN count(*) = 1 THEN decode(first(content))
                       ELSE error('Expected one historical producer member') END,
           'a632b41cd360b31e2104496d249ba872426e27b406c79e528823a620f85ad339'
    FROM read_blob(getenv('LPSN_OLD'))
    UNION ALL
    SELECT 'new', CASE WHEN count(*) = 1 THEN decode(first(content))
                       ELSE error('Expected one corrected producer member') END,
           '35cf0401dbf940d3d0f9f048954b4b5148588a471480bb87138f38f20dfa1c80'
    FROM read_blob(getenv('LPSN_NEW'))
), verified AS (
    SELECT stage, CASE WHEN sha256(payload) = expected_sha256 THEN payload
                       ELSE error('Unexpected producer member digest') END AS payload
    FROM inputs
), lines AS (
    SELECT stage, unnest(string_split(payload, chr(10))) AS line FROM verified
), fields AS (
    SELECT stage, string_split(line, chr(9)) AS f FROM lines WHERE line <> ''
)
SELECT stage, f[1] AS subject, f[2] AS predicate, f[3] AS object,
       f[4] AS relation, f[5] AS source
FROM fields WHERE f[1] <> 'subject';

WITH old AS (
    SELECT subject AS taxon, object AS publication, count(*) AS copies
    FROM verified_edges
    WHERE stage = 'old' AND predicate = 'biolink:close_match' AND relation = 'skos:closeMatch'
      AND source = 'infores:lpsn' AND regexp_full_match(subject, 'lpsn:[0-9]+')
      AND (starts_with(object, 'doi:') OR starts_with(object, 'PMID:'))
      AND ((SELECT phase FROM run_config) = 'full'
           OR (subject = 'lpsn:5520' AND object = 'doi:10.1099/ijsem.0.003609'))
    GROUP BY subject, object
), corrected AS (
    SELECT object AS taxon, subject AS publication, count(*) AS copies FROM verified_edges
    WHERE stage = 'new' AND predicate = 'biolink:mentions'
      AND relation = 'IAO:0000142' AND source = 'infores:lpsn'
    GROUP BY object, subject
), retained AS (
    SELECT subject AS taxon, object AS publication, count(*) AS copies FROM verified_edges
    WHERE stage = 'new' AND predicate = 'biolink:close_match' AND source = 'infores:lpsn'
    GROUP BY subject, object
)
SELECT (SELECT phase FROM run_config) AS phase, coalesce(sum(old.copies), 0)::BIGINT AS historical_rows,
       count(*) AS distinct_historical_pairs,
       count(*) FILTER (WHERE corrected.copies = 1) AS exactly_one_corrected_row,
       count(*) FILTER (WHERE corrected.copies IS NULL) AS missing_corrected_pair,
       count(*) FILTER (WHERE corrected.copies > 1) AS multiple_corrected_rows,
       count(*) FILTER (WHERE retained.copies > 0) AS retained_old_direction
FROM old LEFT JOIN corrected USING (taxon, publication) LEFT JOIN retained USING (taxon, publication);
