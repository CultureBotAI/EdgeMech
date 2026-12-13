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

CREATE TEMP VIEW held AS
    SELECT 'M1' AS host, doi FROM read_csv('by-doi.tsv', delim = '\t', header = true)
    WHERE verified_body_records > 0
    UNION ALL
    SELECT DISTINCT 'M5' AS host, unnest(entry.matching_dois) AS doi
    FROM (SELECT unnest(objects) AS entry FROM read_json_auto('m5-audit.json'))
    WHERE entry.kind IN ('pdf','fulltext') AND entry.state = 'verified_local_bytes';

SELECT host, doi = '10.1128/msphere.00237-17' AS common_compilation,
       count(*) AS held_works, count_if(qualified_field > 0) AS works_with_fields,
       sum(qualified_field) AS field_pairs,
       sum(qualified_field_outside_census) AS pairs_outside_combined,
       sum(qualified_field_outside_census_public_m5) AS pairs_outside_public_m5
FROM held JOIN coverage USING (doi)
GROUP BY host, common_compilation
ORDER BY host, common_compilation;
