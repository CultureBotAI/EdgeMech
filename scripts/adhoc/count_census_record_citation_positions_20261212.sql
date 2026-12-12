-- Count native BacDive DOI mentions on records linked to the Task160 census.
-- EdgeMech review coverage, 2026-12-12. Run DuckDB in the private evidence root.
-- Output is one row per literal DOI and citation role. For the physical
-- canary, SET VARIABLE selected_doi = '10.1099/00207713-29-4-273' first.
-- An unset variable selects all works. An occurrence's link to a record
-- establishes neither its generating field nor a reviewer's reading of a work.

-- Authenticate the three consumed data files before interpreting their fields.
SET VARIABLE verified_inputs = (
    SELECT CASE WHEN count(*) = 3 AND bool_and(sha256(content) = expected.sha)
                THEN true ELSE error('Task160 citation input checksum mismatch') END
    FROM read_blob([
        'task160-census-276-20261212/handoff/exact-767.tsv',
        'bridge-full/locators.parquet',
        'all-bacdive-doi-locators/full/mentions.parquet'
    ])
    JOIN (VALUES
        ('task160-census-276-20261212/handoff/exact-767.tsv', '93834cda8355d650a6bd349b7e5b477bba0d1d5862f5bfd880b36e645aa1f902'),
        ('bridge-full/locators.parquet', '802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b'),
        ('all-bacdive-doi-locators/full/mentions.parquet', 'c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa')
    ) AS expected(filename, sha) USING (filename)
);

WITH census AS (
    SELECT * FROM read_csv('task160-census-276-20261212/handoff/exact-767.tsv',
        header=false, delim='\t',
        columns={'ordinal':'BIGINT', 'occurrence_id':'VARCHAR', 'row_sha256':'VARCHAR', 'role':'VARCHAR'})
), census_records AS (
    -- A record can appear through several locator roles or several originals.
    -- A shared authored/historical original counts as authored.
    SELECT locator.bacdive_id,
           bool_or(census.role IN ('authored', 'authored_and_historical')) AS has_authored
    FROM 'bridge-full/locators.parquet' AS locator
    JOIN census ON locator.row_number = census.ordinal AND locator.occurrence_id = census.occurrence_id
    GROUP BY locator.bacdive_id
), positions AS (
    SELECT m.normalized_doi AS doi, m.role, r.has_authored,
           bool_or(r.has_authored) OVER (PARTITION BY m.normalized_doi) AS work_has_authored,
           count(r.bacdive_id) OVER (PARTITION BY m.normalized_doi) > 0 AS work_has_documented
    FROM 'all-bacdive-doi-locators/full/mentions.parquet' AS m
    LEFT JOIN census_records AS r USING (bacdive_id)
    WHERE getvariable('selected_doi') IS NULL OR m.normalized_doi = getvariable('selected_doi')
)
SELECT doi, role, count(*) AS literal_positions,
       count(*) FILTER (WHERE has_authored) AS on_authored_record,
       count(*) FILTER (WHERE has_authored = false) AS on_other_documented_record,
       count(*) FILTER (WHERE has_authored IS NULL AND work_has_authored) AS authored_record_elsewhere,
       count(*) FILTER (WHERE has_authored IS NULL AND work_has_authored = false
                              AND work_has_documented) AS other_documented_record_elsewhere,
       count(*) FILTER (WHERE NOT work_has_documented) AS no_documented_record_for_work
FROM positions
GROUP BY doi, role
ORDER BY doi, role;
