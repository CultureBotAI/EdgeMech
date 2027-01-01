-- September BacDive DOI coverage, 2026-12-13. Inputs are the private case
-- coverage, per-DOI availability TSV, and dated M5 stock audit JSON. Report
-- eligible pairs on works with a verified body for the EdgeMech holdings audit.
CREATE TEMP TABLE coverage (
    doi VARCHAR PRIMARY KEY, qualified_field BIGINT,
    qualified_field_outside_census BIGINT, qualified_field_outside_census_public_m5 BIGINT
);
INSERT INTO coverage
    SELECT doi, qualified_field, qualified_field_outside_census, qualified_field_outside_census_public_m5
    FROM read_csv('coverage.tsv.gz', delim = '\t', header = true);

CREATE TEMP TABLE m1_keys (
    doi VARCHAR PRIMARY KEY, verified_body_records INTEGER NOT NULL CHECK (verified_body_records >= 0)
);
INSERT INTO m1_keys SELECT doi, verified_body_records FROM read_csv('by-doi.tsv', delim = '\t', header = true);
CREATE TEMP TABLE m5_audit AS SELECT * FROM read_json_auto('m5-audit.json');

-- These checks apply to this dated comparison. The signed roster includes
-- zero-match works, so an inner join over the positive subset cannot prove coverage.
CREATE TEMP TABLE verified_inputs (passed BOOLEAN NOT NULL CHECK (passed));
INSERT INTO verified_inputs
    SELECT (SELECT count(*) FROM coverage) = 85186 AND NOT EXISTS (
        SELECT 1 FROM coverage FULL OUTER JOIN m1_keys ON coverage.doi = m1_keys.doi
        WHERE coverage.doi IS NULL OR m1_keys.doi IS NULL
    );
INSERT INTO verified_inputs
    SELECT count(*) = 1 AND bool_and(
        host = 'm5' AND only_doi IS NULL AND selected_roster_keys = 84671
        AND roster_sha256 = '82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0'
        AND len(objects) = 78
    ) FROM m5_audit;

CREATE TEMP VIEW held AS
    SELECT 'M1' AS host, doi FROM m1_keys
    WHERE verified_body_records > 0
    UNION ALL
    SELECT DISTINCT 'M5' AS host, unnest(entry.matching_dois) AS doi
    FROM (SELECT unnest(objects) AS entry FROM m5_audit)
    WHERE entry.kind IN ('pdf','fulltext') AND entry.state = 'verified_local_bytes';

SELECT host, doi = '10.1128/msphere.00237-17' AS common_compilation,
       count(*) AS held_works, count_if(qualified_field > 0) AS works_with_fields,
       sum(qualified_field) AS field_pairs,
       sum(qualified_field_outside_census) AS pairs_outside_combined,
       sum(qualified_field_outside_census_public_m5) AS pairs_outside_public_m5
FROM held JOIN coverage USING (doi)
WHERE (SELECT count(*) FROM verified_inputs) = 2
GROUP BY host, common_compilation
ORDER BY host, common_compilation;
