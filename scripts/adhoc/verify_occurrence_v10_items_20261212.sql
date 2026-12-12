-- Verify the BacDive v10 citation lookup at release-occurrence scope, EdgeMech, 2026-12-12.
-- From the private doi-and-scope root, set S to this checkout's scripts/adhoc directory:
--   python "$S/export_occurrence_v10_items_20261212.py" prepare
--   shasum -a 256 -c bacdive-work-occurrence-index-20261212/verified/SOURCES.sha256
--   python "$S/export_occurrence_v10_items_20261212.py" verify
-- Reads the independent portable table, exact-774, the explicit-locator bridge and
-- its eligibility comparison. Writes a true pilot, positive case/item pairs, all
-- case counts including zeroes, and inclusive/exclusive population counts to TSV.
SELECT CASE WHEN getvariable('export_stage') IS NULL
            THEN error('Run export_occurrence_v10_items_20261212.py to stage the outputs')
            ELSE 'verified' END AS staging_directory;
SET threads = 2;
SET memory_limit = '768MB';

SELECT CASE WHEN sha256(content)='c2d534781dd2c93cd33e6bda79d2dab2240400555da65a2dd420c08fcce7c421'
            THEN 'verified' ELSE error('Portable source table differs') END AS portable
FROM read_text('occurrence-citation-item-lookup-774-20261212/portable-items.tsv');

CREATE TEMP VIEW verified_items AS
SELECT bacdive_id::BIGINT AS bacdive_id, regexp_extract(item_pointer, '^/[0-9]+') AS record_pointer,
       item_pointer, route AS role, coalesce(native_pmid_fields, '{}')::JSON AS native_pmid_fields,
       attributed_pmid, doi AS attributed_doi, reference_id,
       CASE WHEN route='record_numbered_title' THEN 4 WHEN doi IS NULL THEN 2 ELSE 1 END AS role_bit
FROM read_csv('occurrence-citation-item-lookup-774-20261212/portable-items.tsv',
              delim='\t', header=true, all_varchar=true);

-- Every explicit row in the gross locator bridge is eligible at this cutoff.
WITH receipt AS (
    SELECT content, content::JSON AS doc FROM read_text('eligible-bacdive-full.json')
)
SELECT CASE WHEN sha256(content)='dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24'
                 AND (doc->>'bridge_sha256')='802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b'
                 AND (doc->>'scope_manifest_sha256')='cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8'
                 AND (doc->>'$.graph_occurrences.excluded.any_explicit_locator')='0'
                 AND (doc->>'$.graph_occurrences.eligible.any_explicit_locator')='4385823'
                 AND (doc->>'$.graph_occurrences.gross.any_explicit_locator')='4385823'
            THEN 'verified' ELSE error('Incompatible release locator scope') END AS eligible_bridge
FROM receipt;

SELECT CASE WHEN sha256(content)='4d4b3e8da399728148c3f61ba1767dfbe1aeb1b4f617a8897303f8e1db6ee64c'
            THEN 'verified' ELSE error('Census differs') END AS exact_census
FROM read_text('task170-census-283-20261212/handoff/exact-774.tsv');

CREATE TEMP VIEW documented_cases AS
SELECT ordinal, occurrence_id, row_sha256
FROM read_csv('task170-census-283-20261212/handoff/exact-774.tsv', delim='\t', header=false,
              columns={'ordinal':'BIGINT','occurrence_id':'VARCHAR','row_sha256':'VARCHAR','census_role':'VARCHAR'});

CREATE TEMP VIEW explicit_locators AS
SELECT row_number AS ordinal, occurrence_id, bacdive_id
FROM read_parquet('bridge-full/locators.parquet');

-- This control is outside the census. Its release-row SHA covers line 1643044 including LF.
CREATE TEMP MACRO named_v10_items(pilot) AS TABLE
WITH selected AS (
    SELECT * FROM documented_cases WHERE NOT pilot
    UNION ALL
    SELECT 1643043, 'urn:kg-microbe:occurrence:v1:f4adc5d878403bb919ae398cf0c360100ae49ebaec4e86a73b658820d7291a49',
           '2249360fc573fff5f336ce351dc3edeb6614fa7bbf1fe249cf7b53380d9e7eec' WHERE pilot
)
SELECT DISTINCT c.ordinal, c.occurrence_id, c.row_sha256, i.bacdive_id, i.record_pointer, i.item_pointer,
       i.role, i.native_pmid_fields, i.attributed_pmid, i.attributed_doi, i.reference_id
FROM selected c JOIN explicit_locators b USING (ordinal, occurrence_id)
JOIN verified_items i USING (bacdive_id)
ORDER BY c.ordinal, i.bacdive_id, i.record_pointer, i.item_pointer;

COPY (SELECT * FROM named_v10_items(true))
TO (getvariable('export_stage') || '/independent-pilot.tsv') (HEADER, DELIMITER '\t');
SELECT CASE WHEN sha256(content)='ea81827f143510e93aa7c893de0c3321a8f4a55ae5d3ee3beb400ec72ee99b37'
            THEN 'verified' ELSE error('Saved physical pilot differs') END AS physical_pilot
FROM read_text(getvariable('export_stage') || '/independent-pilot.tsv');

CREATE TEMP TABLE census_items AS SELECT * FROM named_v10_items(false);
CREATE TEMP VIEW case_item_counts AS
SELECT c.ordinal, c.occurrence_id, c.row_sha256, count(h.item_pointer) AS positions,
       count(DISTINCT h.record_pointer) AS matching_records
FROM documented_cases c LEFT JOIN census_items h USING (ordinal, occurrence_id, row_sha256)
GROUP BY ALL ORDER BY c.ordinal;

CREATE TEMP VIEW population_overlap AS
WITH record_roles AS (
    SELECT bacdive_id, bit_or(role_bit) AS role_mask FROM verified_items GROUP BY bacdive_id
), original_roles AS (
    SELECT b.ordinal, bit_or(r.role_mask) AS role_mask
    FROM explicit_locators b JOIN record_roles r USING (bacdive_id) GROUP BY b.ordinal
), masks(bits, category) AS (VALUES
    (0,'any'), (1,'assigned_pmid'), (2,'unresolved_pmid'), (4,'numbered_title'),
    (3,'assigned_and_unresolved'), (5,'assigned_and_title'), (6,'unresolved_and_title'),
    (7,'all_three')
)
SELECT bits, category, count(*) FILTER (WHERE (role_mask & bits)=bits) AS inclusive_originals,
       CASE WHEN bits<>0 THEN count(*) FILTER (WHERE role_mask=bits) END AS exclusive_originals
FROM masks CROSS JOIN original_roles GROUP BY bits, category ORDER BY bits;

COPY (SELECT * FROM census_items ORDER BY ordinal, bacdive_id, record_pointer, item_pointer)
TO (getvariable('export_stage') || '/independent-case-items.tsv') (HEADER, DELIMITER '\t');
COPY (SELECT * FROM case_item_counts ORDER BY ordinal)
TO (getvariable('export_stage') || '/independent-case-counts.tsv') (HEADER, DELIMITER '\t');
COPY (SELECT * FROM population_overlap ORDER BY bits)
TO (getvariable('export_stage') || '/independent-population.tsv') (HEADER, DELIMITER '\t');
