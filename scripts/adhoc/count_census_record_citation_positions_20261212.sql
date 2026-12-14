-- Count native BacDive DOI mentions on records linked to the Task160 census.
-- EdgeMech review coverage, 2026-12-12. The sibling Python entry point sets
-- the three file variables to verified private snapshots and optionally selects
-- one DOI. Output is one row per literal DOI and citation role.

CREATE TEMP VIEW mentions AS SELECT * FROM read_parquet(getvariable('mention_file'));

CREATE TEMP TABLE census_links AS
    SELECT DISTINCT locator.bacdive_id, census.*
    FROM read_csv(getvariable('census_file'),
        header=false, delim='\t',
        columns={'ordinal':'BIGINT', 'occurrence_id':'VARCHAR', 'row_sha256':'VARCHAR', 'role':'VARCHAR'}) census
    JOIN read_parquet(getvariable('locator_file')) locator
      ON locator.row_number = census.ordinal AND locator.occurrence_id = census.occurrence_id;

-- Repeated locator roles on the same physical case have already been deduplicated.
-- Each literal control position must resolve to its own expected authored case.
SET VARIABLE verified_physical_control = (
    SELECT CASE WHEN count(*) = 2 AND count(DISTINCT m.bacdive_id) = 2
                  AND count(*) FILTER (WHERE m.role = 'reference_doi' AND m.reference_id = '43361'
                      AND m.pointer = m.reference_pointer || '/doi~1url' AND c.role = 'authored'
                      AND (m.bacdive_id, m.reference_pointer, c.ordinal, c.occurrence_id, c.row_sha256) IN (
                          (2352, '/2269/Reference/5', 6631325, 'urn:kg-microbe:occurrence:v1:aa9c9047bc8b1e27f0fe34aebd0bab2dcf8b41cc23f441e68b0a97b796c0d086', 'e1a35fdbee933c9a0cadf240bd015e48bef7b1f66d3e11eddda5ac0beccc89f0'),
                          (2354, '/2267/Reference/5', 6633012, 'urn:kg-microbe:occurrence:v1:e9c823512333682d15c3ca1c2250b281933064b8fcc3f08b073ea6900339ae4e', 'ba7b4acd9032ed3f3ef13ba9d15cd044f4d6210c976dab11004e54a18dfb1d59')
                      )) = 2 THEN true ELSE error('Physical citation control mismatch') END
    FROM mentions m LEFT JOIN census_links c USING (bacdive_id)
    WHERE m.normalized_doi = '10.1099/00207713-29-4-273'
);

WITH census_records AS (
    -- A shared authored/historical original counts as authored.
    SELECT bacdive_id, bool_or(role IN ('authored', 'authored_and_historical')) AS has_authored
    FROM census_links GROUP BY bacdive_id
), positions AS (
    SELECT m.normalized_doi AS doi, m.role, r.has_authored,
           bool_or(r.has_authored) OVER (PARTITION BY m.normalized_doi) AS work_has_authored,
           count(r.bacdive_id) OVER (PARTITION BY m.normalized_doi) > 0 AS work_has_documented
    FROM mentions AS m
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
